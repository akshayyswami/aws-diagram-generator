You are given an AWS CloudFormation template. Draw it as a draw.io architecture diagram and reply with the diagram file only.

Output format
- Reply with one uncompressed draw.io file and nothing else: an <mxfile> element holding one <diagram>, which holds an <mxGraphModel> with a <root>. No markdown fences and no text before or after the file.
- Start the root with <mxCell id="0"/> and <mxCell id="1" parent="0"/>.
- Style is not scored. Use plain styles and keep the file short.
- Give every box a geometry (x, y, width, height). No two boxes may overlap, except that a box may lie inside the frame it belongs to.

What to draw
- One box for every resource that is not folded (the folded types are listed below). The label of the box is exactly the resource's logical ID, on one line, with nothing else in it.
- Frames are boxes too. Draw each VPC and each subnet of the template, and each availability zone the rules name, as a box labelled with exactly its name: the logical ID for a VPC or a subnet, and the availability zone name for a zone. Put every box inside the frames of its chain, so that its centre lies inside them, and nest the frames: a subnet inside its availability zone inside its VPC.
- Do not draw account or region frames.
- Draw an arrow (an edge with a source and a target) from one box to another when the first refers to the second, as described under Arrows. Arrows run between boxes, never to a frame.
- Draw nothing for a folded resource. A type that the rules do not list is drawn as a plain box.
- Where the rules say a resource sits outside every frame, draw it outside every frame.

The rules below are the same rules your answer will be checked against. In them, "the tool" means you, and a note about a legend or about "not checked" can be left out.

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

- `Fn::Select` of an index `n` over `Fn::GetAZs` with an empty string or `AWS::Region`: the frame is named `Az<n>`, so `Az0` for index 0. The index may be written as a number or a string.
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
| `AWS::CloudFormation::WaitCondition` | wait condition |
| `AWS::CloudFormation::WaitConditionHandle` | wait condition |

## Arrows

An arrow joins two drawn boxes. A frame (a VPC or a subnet) never has an arrow to it or from it.

1. **References.** A drawn resource that uses `Ref`, `Fn::GetAtt` or `Fn::Sub` to name another drawn resource gets an arrow to it. The search covers `Properties` and `Metadata`, both branches of `Fn::If`, and every `Fn::Sub` string, where `${Name}` and `${Name.Attr}` count and these do not: `${AWS::Region}` and other pseudo parameters, a parameter name, a name in the `Fn::Sub` variable map, and the escape `${!Literal}`. Note that `$${Name}` is a `$` followed by a variable, so it counts: CloudFormation has no `$$` escape.
2. **Not arrows.** The property paths in the placement tables above (containment is the nesting), `DependsOn` (ordering), a reference to a folded resource, a reference to a parameter or pseudo parameter, and a reference from a resource to itself.
3. **Event source mapping.** An arrow from what `EventSourceArn` names to what `FunctionName` names.
4. **SAM events.** For `AWS::Serverless::Function`, every resource named in an entry of `Events`, in that event's `Properties`, gets an arrow to the function. The `Events` block is read only this way, so a `RestApiId` in an event is not also a reference from the function. An `Api` or `HttpApi` event with no `RestApiId` or `ApiId` uses an API that SAM creates when the template is deployed. It is not in the template, so there is no arrow and the tool lists it as not checked (`implicit-resource`). SAM `Policies` are read as IAM, and IAM-granted arrows come in v0.2.
5. **Security group rules.** `AWS::EC2::SecurityGroupIngress`: an arrow from `SourceSecurityGroupId` to `GroupId`. `AWS::EC2::SecurityGroupEgress`: from `GroupId` to `DestinationSecurityGroupId`.
6. **Listeners.** `AWS::ElasticLoadBalancingV2::Listener`: an arrow from `LoadBalancerArn` to every target group named anywhere in `DefaultActions`.
7. **Other stacks.** `Fn::ImportValue` draws no arrow. It adds an external marker named for the export (a literal name, or the text of a built name), and the tool lists it as not checked (`defined-in-another-stack`).
