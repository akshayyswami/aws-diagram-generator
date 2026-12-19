# How resources are placed and labelled

This page is the written rule that the hand labels in `evals/labels/` and the code in `src/aws_diagram_generator/core/` both follow. Labels are written from the template text and this page, never from the tool's output. If the code and this page disagree, one of them has a bug, and a test compares the tables below with the catalogue in the code.

## The chain

Every drawn resource has a chain: the frames around it, outermost first, written as logical IDs and frame names. The frames are the VPC, the availability zone (AZ) and the subnet. `[]` means outside every frame. Account and region frames come from flags, are off by default, and are never part of a chain.

| Resource | Chain |
|---|---|
| a VPC | `[]` |
| a subnet in an AZ, in a VPC | `[Vpc, Az0]` (VPC, then the AZ frame) |
| a resource in that subnet | `[Vpc, Az0, SubnetA]` |
| a resource in two subnets of one AZ | `[Vpc, Az0]` |
| a resource in subnets of two AZs | `[Vpc]`, drawn once |
| a resource with no VPC setting | `[]` |

The rule: a resource sits in the lowest frame that holds all of its subnets. In code terms, it takes the longest shared start of the frame paths of its subnets.

### Availability zone names

The AZ frame is named from the subnet's `AvailabilityZone` property.

- `Fn::Select` of an index `n` over `Fn::GetAZs` with an empty string or `AWS::Region`: the frame is named `Az<n>`, so `Az0` for index 0. The index may be written as a number or as a string of ASCII digits, at most 9 of them. Any other string, such as a superscript two or a very long run of digits, is not an index.
- A plain string such as `us-east-1a`: the frame is named with that string.
- Anything else, or no `AvailabilityZone` at all: the subnet sits directly under its VPC, with no AZ frame, and the tool lists it as not checked (`az-unresolved`).

An `Az0` from `Fn::GetAZs` and a literal `us-east-1a` are different names even when they may be the same zone. The template does not say, so the tool does not guess.

### When the template does not say

The tool never guesses a frame. In each case below the resource is drawn outside every frame (`[]`) and listed as not checked, with the code in brackets.

- A subnet list that is not a list of `Ref` to a subnet in this template, for example a parameter, an `Fn::ImportValue` or a literal ID (`subnet-unresolved`).
- A VPC ID that is not a `Ref` to a VPC in this template (`vpc-unresolved`). A subnet with such a VPC is a frame of its own at the outer level, and the resources in it have the chain `[SubnetName]`.
- An `Fn::If` anywhere in the property that holds the subnets (`conditional-placement`).

A property that is absent is not "not checked". No `VpcConfig` means no VPC, and the chain is `[]` with no note.

## Which properties place a resource

Only the types in these tables are placed. A type that is not listed is drawn outside every frame, even if it can live in a VPC. That is a limit of the tool and it is on the README's Limits list.

### By subnet

| Type | Properties holding the subnets |
|---|---|
| `AWS::Lambda::Function` | `VpcConfig.SubnetIds` |
| `AWS::Serverless::Function` | `VpcConfig.SubnetIds` |
| `AWS::EC2::Instance` | `SubnetId`, `NetworkInterfaces[].SubnetId` |
| `AWS::EC2::NatGateway` | `SubnetId` |
| `AWS::EC2::NetworkInterface` | `SubnetId` |
| `AWS::EFS::MountTarget` | `SubnetId` |
| `AWS::ElasticLoadBalancingV2::LoadBalancer` | `Subnets`, `SubnetMappings[].SubnetId` |
| `AWS::ElasticLoadBalancing::LoadBalancer` | `Subnets` |
| `AWS::AutoScaling::AutoScalingGroup` | `VPCZoneIdentifier` |
| `AWS::ECS::Service` | `NetworkConfiguration.AwsvpcConfiguration.Subnets` |
| `AWS::EKS::Cluster` | `ResourcesVpcConfig.SubnetIds` |
| `AWS::EC2::VPCEndpoint` | `SubnetIds` (with no `SubnetIds`, the VPC, see below) |
| `AWS::OpenSearchService::Domain` | `VPCOptions.SubnetIds` |
| `AWS::Elasticsearch::Domain` | `VPCOptions.SubnetIds` |
| `AWS::MSK::Cluster` | `BrokerNodeGroupInfo.ClientSubnets` |

### By subnet group

The property holds a `Ref` to a subnet group in this template, and the subnets are the group's `SubnetIds`.

| Type | Property | Group type |
|---|---|---|
| `AWS::RDS::DBInstance` | `DBSubnetGroupName` | `AWS::RDS::DBSubnetGroup` |
| `AWS::RDS::DBCluster` | `DBSubnetGroupName` | `AWS::RDS::DBSubnetGroup` |
| `AWS::ElastiCache::CacheCluster` | `CacheSubnetGroupName` | `AWS::ElastiCache::SubnetGroup` |
| `AWS::ElastiCache::ReplicationGroup` | `CacheSubnetGroupName` | `AWS::ElastiCache::SubnetGroup` |

A group name written as a plain string cannot be followed, so it is `subnet-unresolved`.

### By VPC only

The chain is `[Vpc]` where the property is a `Ref` to a VPC in this template.

| Type | Property |
|---|---|
| `AWS::EC2::SecurityGroup` | `VpcId` |
| `AWS::EC2::RouteTable` | `VpcId` |
| `AWS::ElasticLoadBalancingV2::TargetGroup` | `VpcId` |
| `AWS::EC2::VPCEndpoint` without `SubnetIds` | `VpcId` |

### Frames

`AWS::EC2::VPC` and `AWS::EC2::Subnet` are frames. They are drawn, they count in the number, and their own chain is the frames around them (see the first table).

## What is folded

A folded resource is not drawn. It is counted, given a reason, and listed in the legend. Every template resource is drawn, folded or a generic box, and the count of those that are none of the three (`unaccounted`) must be 0.

| Type | Reason |
|---|---|
| any type starting `AWS::IAM::` | IAM plumbing |
| `AWS::Lambda::Permission` | Lambda permission |
| `AWS::Lambda::Version` | Lambda version |
| `AWS::Lambda::Alias` | Lambda alias |
| `AWS::Lambda::EventInvokeConfig` | Lambda invoke settings |
| `AWS::Lambda::EventSourceMapping` | event source mapping, drawn as an arrow |
| `AWS::EC2::Route` | route |
| `AWS::EC2::SubnetRouteTableAssociation` | route table association |
| `AWS::EC2::SubnetNetworkAclAssociation` | network ACL association |
| `AWS::EC2::NetworkAclEntry` | network ACL rule |
| `AWS::EC2::VPCGatewayAttachment` | gateway attachment |
| `AWS::EC2::EIPAssociation` | address association |
| `AWS::EC2::VPCCidrBlock` | extra VPC address range |
| `AWS::EC2::SubnetCidrBlock` | extra subnet address range |
| `AWS::EC2::SecurityGroupIngress` | security group rule, drawn as an arrow |
| `AWS::EC2::SecurityGroupEgress` | security group rule, drawn as an arrow |
| `AWS::RDS::DBSubnetGroup` | subnet group, used for placement |
| `AWS::ElastiCache::SubnetGroup` | subnet group, used for placement |
| `AWS::S3::BucketPolicy` | resource policy |
| `AWS::SQS::QueuePolicy` | resource policy |
| `AWS::SNS::TopicPolicy` | resource policy |
| `AWS::KMS::Alias` | key alias |
| `AWS::ElasticLoadBalancingV2::Listener` | listener, drawn as an arrow |
| `AWS::ElasticLoadBalancingV2::ListenerRule` | listener rule |
| `AWS::ApiGateway::Resource` | API definition part |
| `AWS::ApiGateway::Method` | API definition part |
| `AWS::ApiGateway::Deployment` | API deployment |
| `AWS::ApiGateway::Stage` | API deployment |
| `AWS::ApiGatewayV2::Route` | API definition part |
| `AWS::ApiGatewayV2::Integration` | API definition part |
| `AWS::ApiGatewayV2::Deployment` | API deployment |
| `AWS::ApiGatewayV2::Stage` | API deployment |
| `AWS::CDK::Metadata` | CDK usage counter |
| `AWS::CloudFormation::WaitCondition` | wait condition |
| `AWS::CloudFormation::WaitConditionHandle` | wait condition |

## What is drawn with a shape

About 45 common types get a box with their own name and a draw.io AWS icon (`core/shapes.py`). The list is in `src/aws_diagram_generator/core/catalog.py` and is the source for the reference table that ships with the README. Any other type is drawn as a dashed generic box, listed as not checked with the code `no-icon`. It is never dropped. A generic box still has a chain, found by the tables above.

`AWS::CloudFormation::Stack` is drawn, and listed as not checked (`nested-stack`), because the tool does not open the nested template.

## Arrows

An arrow joins two drawn boxes. A frame (a VPC or a subnet) never has an arrow to it or from it.

1. **References.** A drawn resource that uses `Ref`, `Fn::GetAtt` or `Fn::Sub` to name another drawn resource gets an arrow to it. The search covers `Properties` and `Metadata`, both branches of `Fn::If`, and every `Fn::Sub` string, where `${Name}` and `${Name.Attr}` count and these do not: `${AWS::Region}` and other pseudo parameters, a parameter name, a name in the `Fn::Sub` variable map, and the escape `${!Literal}`. Note that `$${Name}` is a `$` followed by a variable, so it counts: CloudFormation has no `$$` escape.
2. **Not arrows.** The property paths in the placement tables above (containment is the nesting), `DependsOn` (ordering), a reference to a folded resource, a reference to a parameter or pseudo parameter, and a reference from a resource to itself.
3. **Event source mapping.** An arrow from what `EventSourceArn` names to what `FunctionName` names.
4. **SAM events.** For `AWS::Serverless::Function`, every resource named in an entry of `Events`, in that event's `Properties`, gets an arrow to the function. The `Events` block is read only this way, so a `RestApiId` in an event is not also a reference from the function. An `Api` or `HttpApi` event with no `RestApiId` or `ApiId` uses an API that SAM creates when the template is deployed. It is not in the template, so there is no arrow and the tool lists it as not checked (`implicit-resource`). SAM `Policies` are read as IAM, and IAM-granted arrows come in v0.2.
5. **Security group rules.** `AWS::EC2::SecurityGroupIngress`: an arrow from `SourceSecurityGroupId` to `GroupId`. `AWS::EC2::SecurityGroupEgress`: from `GroupId` to `DestinationSecurityGroupId`.
6. **Listeners.** `AWS::ElasticLoadBalancingV2::Listener`: an arrow from `LoadBalancerArn` to every target group named anywhere in `DefaultActions`.
7. **Other stacks.** `Fn::ImportValue` draws no arrow. It adds an external marker named for the export (a literal name, or the text of a built name), and the tool lists it as not checked (`defined-in-another-stack`).

## Conditions and cycles

- A resource with a `Condition` is drawn and marked conditional. The condition is never evaluated.
- References that form a cycle (counting `DependsOn`) are reported once per cycle as `circular-reference`. Both resources are still drawn.
- Two security groups that name each other through separate rule resources are not a cycle: neither group refers to a rule.

## Limits on input

The tool refuses a template, with a non-zero exit and one of these codes, when it is over a limit or unsafe. It never draws part of it.

| Code | Default | Where it comes from |
|---|---|---|
| `too-large` | 1,048,576 bytes | CloudFormation's own template size limit |
| `too-many-resources` | 500 | CloudFormation's own resource limit per stack |
| `too-deep` | 64 levels of nesting | real templates stay under about 25 |
| `unsafe-tag` | any YAML tag outside the CloudFormation set | `!!python/object` and the like |
| `alias` | any YAML alias or merge key | CloudFormation does not support them either |
| `frame-name-clash` | a subnet and an availability zone of one VPC with the same name | a chain of frame names could not tell the two apart, so one of them would be drawn as the other. The text is fixed and holds no name from the template. |
| `duplicate-key` | any mapping with a repeated key | what is drawn would depend on the loader |
| `parse-error` | text that is not JSON or YAML | |
| `not-a-template` | no `Resources` mapping | |
| `unreadable` | the file cannot be opened | missing, a folder or no permission |

A file is read up to the size limit plus one byte, so a very large file is refused without being read to the end.

## Other things listed as not checked

These do not stop a picture. Each is a note in the IR with a code, the resource it is about and a short detail. The placement codes are explained above.

| Code | When |
|---|---|
| `no-icon` | the type has no shape yet, so it is a generic box |
| `nested-stack` | `AWS::CloudFormation::Stack`: the nested template is not opened |
| `defined-in-another-stack` | an `Fn::ImportValue`, listed once per export name |
| `unresolved-reference` | a drawn or generic resource uses `Ref`, `Fn::GetAtt` or `Fn::Sub` on a name that is not a resource, parameter or pseudo parameter of this template, for example the `ServerlessRestApi` that SAM creates |
| `implicit-resource` | a SAM `Api` or `HttpApi` event with no `RestApiId` or `ApiId` |
| `circular-reference` | resources that depend on each other, once per cycle |
| `transform-not-run` | a `Transform` other than `AWS::Serverless-2016-10-31`, or an `Fn::Transform` inside a resource |
| `for-each-not-expanded` | an `Fn::ForEach` key under `Resources`: the loop is not expanded and is not counted as a resource |
| `invalid-resource` | an entry under `Resources` that is not a mapping with a string `Type`. It is counted as `unaccounted`, which must be 0 on a real template |

Two more codes come from drawing, not from the template. They are written into the legend of the file and to stderr, and are not part of the IR:

| Code | When |
|---|---|
| `layout-engine` | Graphviz `dot` was not found or failed, so the nested grid was drawn. With `--layout dot` nothing is written and the exit code is 3 |
| `svg export`, `png export` | `--svg` or `--png` was asked for and draw.io was not found or failed. The `.drawio` file is still written and the exit code is 3 |

## What the number does and does not check

The number is the share of labelled drawn resources whose chain equals the labelled chain. It measures placement by the rules on this page. It does not measure whether the rules suit your account, and a resource type that can sit in a VPC but is not in the tables is placed outside by design. The labels were written from the template text and this page by agent sessions, not by hand, and they were written before the parser. The dev labels and the held-out labels were written by two different sessions, and the session that wrote the parser did not open either set of labels while writing it, and has never opened the held-out stacks or labels. The number is therefore a check that the code follows this page, and that the page is clear enough for two readers to agree. It is not a check against a person's idea of the right diagram.
