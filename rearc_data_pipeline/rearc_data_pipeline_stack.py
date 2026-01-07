"""
from aws_cdk import (
    # Duration,
    Stack,
    # aws_sqs as sqs,
)
from constructs import Construct

class RearcDataPipelineStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs) -> None:
        super().__init__(scope, construct_id, **kwargs)

        # The code that defines your stack goes here

        # example resource
        # queue = sqs.Queue(
        #     self, "RearcDataPipelineQueue",
        #     visibility_timeout=Duration.seconds(300),
        # )
        
"""

from aws_cdk import (
    Stack,
    Duration,
    aws_lambda as _lambda,
    aws_s3 as s3,
    aws_s3_notifications as s3n,
    aws_sqs as sqs,
    aws_events as events,
    aws_events_targets as targets,
    aws_iam as iam,
)
from constructs import Construct

class RearcDataPipelineStack(Stack):

    def __init__(self, scope: Construct, construct_id: str, **kwargs):
        super().__init__(scope, construct_id, **kwargs)

        bucket = s3.Bucket.from_bucket_name(
            self, "ExistingBucket",
            "rearc-bls-pr-data-racks"
        )

        queue = sqs.Queue(self, 
                            "ReportQueue",
                            visibility_timeout=Duration.seconds(310))

        ingest_lambda = _lambda.Function(
            self, "IngestLambda",
            runtime=_lambda.Runtime.PYTHON_3_10,
            handler="handler.handler",
            code=_lambda.Code.from_asset("lambdas/ingest_lambda"),
            timeout=Duration.minutes(5),
        )

        report_lambda = _lambda.Function(
            self, "ReportLambda",
            runtime=_lambda.Runtime.PYTHON_3_10,
            handler="handler.handler",
            code=_lambda.Code.from_asset("lambdas/analytics_lambda"),
            timeout=Duration.minutes(5),
        )

        bucket.grant_read_write(ingest_lambda)
        bucket.grant_read(report_lambda)
        queue.grant_consume_messages(report_lambda)

        bucket.add_event_notification(
            s3.EventType.OBJECT_CREATED,
            s3n.SqsDestination(queue),
            s3.NotificationKeyFilter(prefix="api/")
        )

        report_lambda.add_event_source_mapping(
            "QueueMapping",
            event_source_arn=queue.queue_arn
        )

        rule = events.Rule(
            self, "DailySchedule",
            schedule=events.Schedule.rate(Duration.days(1))
        )
        rule.add_target(targets.LambdaFunction(ingest_lambda))
