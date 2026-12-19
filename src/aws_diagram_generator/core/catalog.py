"""What the tool knows about resource types.

This is the code half of docs/labelling.md. A test compares the tables here with the tables on
that page, because the hand labels are written from the page and the number is only meaningful
when both follow one rule.

* KNOWN_TYPES: about 45 common types that get a box with their own name. The draw.io shape for
  each is added with the writer in M2. Any other type is a generic box, never dropped.
* FOLDED_TYPES and FOLDED_PREFIXES: plumbing that is counted and listed, not drawn.
* SUBNET_CARRIERS, GROUP_CARRIERS and VPC_CARRIERS: the properties that place a resource.
* CONNECTORS: folded types that still give an arrow, because they are the only record of a link.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Pattern = tuple[str, ...]
Kind = Literal["drawn", "generic", "folded"]

NESTED_STACK = "AWS::CloudFormation::Stack"

# Types drawn as frames around other resources, not as boxes.
FRAME_TYPES: dict[str, str] = {"AWS::EC2::VPC": "vpc", "AWS::EC2::Subnet": "subnet"}

KNOWN_TYPES: dict[str, str] = {
    "AWS::ApiGateway::RestApi": "API Gateway REST API",
    "AWS::ApiGatewayV2::Api": "API Gateway HTTP or WebSocket API",
    "AWS::AutoScaling::AutoScalingGroup": "Auto Scaling group",
    "AWS::CloudFormation::Stack": "Nested stack",
    "AWS::CloudFront::Distribution": "CloudFront distribution",
    "AWS::CloudWatch::Alarm": "CloudWatch alarm",
    "AWS::Cognito::UserPool": "Cognito user pool",
    "AWS::DynamoDB::Table": "DynamoDB table",
    "AWS::EC2::EIP": "Elastic IP",
    "AWS::EC2::Instance": "EC2 instance",
    "AWS::EC2::InternetGateway": "Internet gateway",
    "AWS::EC2::NatGateway": "NAT gateway",
    "AWS::EC2::RouteTable": "Route table",
    "AWS::EC2::SecurityGroup": "Security group",
    "AWS::EC2::Subnet": "Subnet",
    "AWS::EC2::VPC": "VPC",
    "AWS::EC2::VPCEndpoint": "VPC endpoint",
    "AWS::ECR::Repository": "ECR repository",
    "AWS::ECS::Cluster": "ECS cluster",
    "AWS::ECS::Service": "ECS service",
    "AWS::EFS::FileSystem": "EFS file system",
    "AWS::EKS::Cluster": "EKS cluster",
    "AWS::ElastiCache::CacheCluster": "ElastiCache cluster",
    "AWS::ElastiCache::ReplicationGroup": "ElastiCache replication group",
    "AWS::ElasticLoadBalancing::LoadBalancer": "Classic load balancer",
    "AWS::ElasticLoadBalancingV2::LoadBalancer": "Load balancer",
    "AWS::ElasticLoadBalancingV2::TargetGroup": "Target group",
    "AWS::Events::Rule": "EventBridge rule",
    "AWS::KMS::Key": "KMS key",
    "AWS::Kinesis::Stream": "Kinesis stream",
    "AWS::KinesisFirehose::DeliveryStream": "Firehose delivery stream",
    "AWS::Lambda::Function": "Lambda function",
    "AWS::Logs::LogGroup": "CloudWatch log group",
    "AWS::OpenSearchService::Domain": "OpenSearch domain",
    "AWS::RDS::DBCluster": "RDS cluster",
    "AWS::RDS::DBInstance": "RDS instance",
    "AWS::Route53::HostedZone": "Route 53 hosted zone",
    "AWS::S3::Bucket": "S3 bucket",
    "AWS::SNS::Topic": "SNS topic",
    "AWS::SQS::Queue": "SQS queue",
    "AWS::SSM::Parameter": "Systems Manager parameter",
    "AWS::SecretsManager::Secret": "Secrets Manager secret",
    "AWS::Serverless::Api": "SAM API",
    "AWS::Serverless::Function": "SAM function",
    "AWS::Serverless::HttpApi": "SAM HTTP API",
    "AWS::Serverless::SimpleTable": "SAM table",
    "AWS::Serverless::StateMachine": "SAM state machine",
    "AWS::StepFunctions::StateMachine": "Step Functions state machine",
}

FOLDED_PREFIXES: tuple[tuple[str, str], ...] = (("AWS::IAM::", "IAM plumbing"),)

FOLDED_TYPES: dict[str, str] = {
    "AWS::ApiGateway::Deployment": "API deployment",
    "AWS::ApiGateway::Method": "API definition part",
    "AWS::ApiGateway::Resource": "API definition part",
    "AWS::ApiGateway::Stage": "API deployment",
    "AWS::ApiGatewayV2::Deployment": "API deployment",
    "AWS::ApiGatewayV2::Integration": "API definition part",
    "AWS::ApiGatewayV2::Route": "API definition part",
    "AWS::ApiGatewayV2::Stage": "API deployment",
    "AWS::CDK::Metadata": "CDK usage counter",
    "AWS::CloudFormation::WaitCondition": "wait condition",
    "AWS::CloudFormation::WaitConditionHandle": "wait condition",
    "AWS::EC2::EIPAssociation": "address association",
    "AWS::EC2::NetworkAclEntry": "network ACL rule",
    "AWS::EC2::Route": "route",
    "AWS::EC2::SecurityGroupEgress": "security group rule, drawn as an arrow",
    "AWS::EC2::SecurityGroupIngress": "security group rule, drawn as an arrow",
    "AWS::EC2::SubnetCidrBlock": "extra subnet address range",
    "AWS::EC2::SubnetNetworkAclAssociation": "network ACL association",
    "AWS::EC2::SubnetRouteTableAssociation": "route table association",
    "AWS::EC2::VPCCidrBlock": "extra VPC address range",
    "AWS::EC2::VPCGatewayAttachment": "gateway attachment",
    "AWS::ElastiCache::SubnetGroup": "subnet group, used for placement",
    "AWS::ElasticLoadBalancingV2::Listener": "listener, drawn as an arrow",
    "AWS::ElasticLoadBalancingV2::ListenerRule": "listener rule",
    "AWS::KMS::Alias": "key alias",
    "AWS::Lambda::Alias": "Lambda alias",
    "AWS::Lambda::EventInvokeConfig": "Lambda invoke settings",
    "AWS::Lambda::EventSourceMapping": "event source mapping, drawn as an arrow",
    "AWS::Lambda::Permission": "Lambda permission",
    "AWS::Lambda::Version": "Lambda version",
    "AWS::RDS::DBSubnetGroup": "subnet group, used for placement",
    "AWS::S3::BucketPolicy": "resource policy",
    "AWS::SNS::TopicPolicy": "resource policy",
    "AWS::SQS::QueuePolicy": "resource policy",
}


@dataclass(frozen=True)
class GroupCarrier:
    """A resource placed through a subnet group: `property` names a `group_type` resource."""

    property: str
    group_type: str


@dataclass(frozen=True)
class Connector:
    """A folded type that still draws an arrow, from what `source` names to what `target` names."""

    source: str
    target: str
    via: str


def _in(*path: str) -> Pattern:
    return ("Properties", *path)


SUBNET_CARRIERS: dict[str, tuple[Pattern, ...]] = {
    "AWS::AutoScaling::AutoScalingGroup": (_in("VPCZoneIdentifier"),),
    "AWS::EC2::Instance": (_in("SubnetId"), _in("NetworkInterfaces", "*", "SubnetId")),
    "AWS::EC2::NatGateway": (_in("SubnetId"),),
    "AWS::EC2::NetworkInterface": (_in("SubnetId"),),
    "AWS::EC2::VPCEndpoint": (_in("SubnetIds"),),
    "AWS::ECS::Service": (_in("NetworkConfiguration", "AwsvpcConfiguration", "Subnets"),),
    "AWS::EFS::MountTarget": (_in("SubnetId"),),
    "AWS::EKS::Cluster": (_in("ResourcesVpcConfig", "SubnetIds"),),
    "AWS::ElasticLoadBalancing::LoadBalancer": (_in("Subnets"),),
    "AWS::ElasticLoadBalancingV2::LoadBalancer": (
        _in("Subnets"),
        _in("SubnetMappings", "*", "SubnetId"),
    ),
    "AWS::Elasticsearch::Domain": (_in("VPCOptions", "SubnetIds"),),
    "AWS::Lambda::Function": (_in("VpcConfig", "SubnetIds"),),
    "AWS::MSK::Cluster": (_in("BrokerNodeGroupInfo", "ClientSubnets"),),
    "AWS::OpenSearchService::Domain": (_in("VPCOptions", "SubnetIds"),),
    "AWS::Serverless::Function": (_in("VpcConfig", "SubnetIds"),),
}

GROUP_CARRIERS: dict[str, GroupCarrier] = {
    "AWS::ElastiCache::CacheCluster": GroupCarrier(
        "CacheSubnetGroupName", "AWS::ElastiCache::SubnetGroup"
    ),
    "AWS::ElastiCache::ReplicationGroup": GroupCarrier(
        "CacheSubnetGroupName", "AWS::ElastiCache::SubnetGroup"
    ),
    "AWS::RDS::DBCluster": GroupCarrier("DBSubnetGroupName", "AWS::RDS::DBSubnetGroup"),
    "AWS::RDS::DBInstance": GroupCarrier("DBSubnetGroupName", "AWS::RDS::DBSubnetGroup"),
}

# The property that holds the subnets of a subnet group.
GROUP_SUBNETS: dict[str, Pattern] = {
    "AWS::ElastiCache::SubnetGroup": _in("SubnetIds"),
    "AWS::RDS::DBSubnetGroup": _in("SubnetIds"),
}

VPC_CARRIERS: dict[str, str] = {
    "AWS::EC2::RouteTable": "VpcId",
    "AWS::EC2::SecurityGroup": "VpcId",
    "AWS::EC2::VPCEndpoint": "VpcId",
    "AWS::ElasticLoadBalancingV2::TargetGroup": "VpcId",
}

CONNECTORS: dict[str, Connector] = {
    "AWS::EC2::SecurityGroupEgress": Connector(
        "GroupId", "DestinationSecurityGroupId", "security-group-rule"
    ),
    "AWS::EC2::SecurityGroupIngress": Connector(
        "SourceSecurityGroupId", "GroupId", "security-group-rule"
    ),
    "AWS::ElasticLoadBalancingV2::Listener": Connector(
        "LoadBalancerArn", "DefaultActions", "listener"
    ),
    "AWS::Lambda::EventSourceMapping": Connector(
        "EventSourceArn", "FunctionName", "event-source-mapping"
    ),
}


def classify(type_name: str) -> tuple[Kind, str | None]:
    """Return how a type is shown: drawn with a shape, folded (with a reason) or a generic box."""
    reason = FOLDED_TYPES.get(type_name)
    if reason is not None:
        return "folded", reason
    for prefix, prefix_reason in FOLDED_PREFIXES:
        if type_name.startswith(prefix):
            return "folded", prefix_reason
    if type_name in KNOWN_TYPES:
        return "drawn", None
    return "generic", None


def format_pattern(pattern: Pattern) -> str:
    """Write a path the way docs/labelling.md does: `NetworkInterfaces[].SubnetId`."""
    parts: list[str] = []
    for part in pattern[1:]:  # the leading "Properties" is left out
        if part == "*":
            parts[-1] += "[]"
        else:
            parts.append(part)
    return ".".join(parts)


def pattern_matches(pattern: Pattern, path: tuple[str | int, ...]) -> bool:
    """True when `path` starts with `pattern`, where `*` stands for any list position."""
    if len(path) < len(pattern):
        return False
    return all(
        isinstance(step, int) if want == "*" else step == want
        for want, step in zip(pattern, path, strict=False)
    )
