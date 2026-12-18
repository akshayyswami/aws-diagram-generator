"""Which draw.io shape each known type gets.

draw.io ships the AWS icons, so a diagram names a shape by its style and no icon file is bundled.
Every `icon` below is the name of a stencil in draw.io's AWS set (`mxgraph.aws4.<icon>`), checked
against the stencil file of the draw.io desktop app with `scripts/check-drawio-shapes.py`. The
colour follows the category colours of the AWS architecture icon set.
"""

from __future__ import annotations

from dataclasses import dataclass

CATEGORY_COLOURS: dict[str, str] = {
    "compute": "#ED7100",
    "containers": "#ED7100",
    "storage": "#7AA116",
    "database": "#C925D1",
    "networking": "#8C4FFF",
    "analytics": "#8C4FFF",
    "integration": "#E7157B",
    "management": "#E7157B",
    "security": "#DD344C",
}

CATEGORY_ORDER = tuple(CATEGORY_COLOURS)


@dataclass(frozen=True)
class Shape:
    icon: str
    category: str

    @property
    def colour(self) -> str:
        return CATEGORY_COLOURS[self.category]


def _s(icon: str, category: str) -> Shape:
    return Shape(icon, category)


SHAPES: dict[str, Shape] = {
    "AWS::ApiGateway::RestApi": _s("api_gateway", "integration"),
    "AWS::ApiGatewayV2::Api": _s("api_gateway", "integration"),
    "AWS::AutoScaling::AutoScalingGroup": _s("auto_scaling2", "compute"),
    "AWS::CloudFormation::Stack": _s("cloudformation", "management"),
    "AWS::CloudFront::Distribution": _s("cloudfront", "networking"),
    "AWS::CloudWatch::Alarm": _s("cloudwatch", "management"),
    "AWS::Cognito::UserPool": _s("cognito", "security"),
    "AWS::DynamoDB::Table": _s("dynamodb", "database"),
    "AWS::EC2::EIP": _s("elastic_ip_address", "networking"),
    "AWS::EC2::Instance": _s("ec2", "compute"),
    "AWS::EC2::InternetGateway": _s("internet_gateway", "networking"),
    "AWS::EC2::NatGateway": _s("nat_gateway", "networking"),
    "AWS::EC2::RouteTable": _s("route_table", "networking"),
    "AWS::EC2::SecurityGroup": _s("security_group", "security"),
    "AWS::EC2::VPCEndpoint": _s("endpoints", "networking"),
    "AWS::ECR::Repository": _s("ecr", "containers"),
    "AWS::ECS::Cluster": _s("ecs", "containers"),
    "AWS::ECS::Service": _s("ecs_service", "containers"),
    "AWS::EFS::FileSystem": _s("elastic_file_system", "storage"),
    "AWS::EKS::Cluster": _s("eks", "containers"),
    "AWS::ElastiCache::CacheCluster": _s("elasticache", "database"),
    "AWS::ElastiCache::ReplicationGroup": _s("elasticache", "database"),
    "AWS::ElasticLoadBalancing::LoadBalancer": _s("elastic_load_balancing", "networking"),
    "AWS::ElasticLoadBalancingV2::LoadBalancer": _s("elastic_load_balancing", "networking"),
    "AWS::ElasticLoadBalancingV2::TargetGroup": _s("elastic_load_balancing", "networking"),
    "AWS::Events::Rule": _s("eventbridge", "integration"),
    "AWS::KMS::Key": _s("key_management_service", "security"),
    "AWS::Kinesis::Stream": _s("kinesis", "analytics"),
    "AWS::KinesisFirehose::DeliveryStream": _s("kinesis_data_firehose", "analytics"),
    "AWS::Lambda::Function": _s("lambda", "compute"),
    "AWS::Logs::LogGroup": _s("cloudwatch", "management"),
    "AWS::OpenSearchService::Domain": _s("elasticsearch_service", "analytics"),
    "AWS::RDS::DBCluster": _s("rds", "database"),
    "AWS::RDS::DBInstance": _s("rds", "database"),
    "AWS::Route53::HostedZone": _s("route_53", "networking"),
    "AWS::S3::Bucket": _s("s3", "storage"),
    "AWS::SNS::Topic": _s("sns", "integration"),
    "AWS::SQS::Queue": _s("sqs", "integration"),
    "AWS::SSM::Parameter": _s("systems_manager", "management"),
    "AWS::SecretsManager::Secret": _s("secrets_manager", "security"),
    "AWS::Serverless::Api": _s("api_gateway", "integration"),
    "AWS::Serverless::Function": _s("lambda", "compute"),
    "AWS::Serverless::HttpApi": _s("api_gateway", "integration"),
    "AWS::Serverless::SimpleTable": _s("dynamodb", "database"),
    "AWS::Serverless::StateMachine": _s("step_functions", "integration"),
    "AWS::StepFunctions::StateMachine": _s("step_functions", "integration"),
}

# The frames. VPC and subnet are resources of the template, and the others come from the flags.
FRAME_STYLES: dict[str, dict[str, str]] = {
    "account": {"icon": "group_account", "colour": "#E7157B", "dashed": "0"},
    "region": {"icon": "group_region", "colour": "#147EBA", "dashed": "1"},
    "vpc": {"icon": "group_vpc", "colour": "#8C4FFF", "dashed": "0"},
    "az": {"icon": "", "colour": "#147EBA", "dashed": "1"},
    "subnet": {"icon": "group_subnet", "colour": "#7AA116", "dashed": "0"},
}


def category_rank(category: str) -> int:
    return CATEGORY_ORDER.index(category)
