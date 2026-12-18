# Notice for the fixture templates

The files in `stacks/` are not part of this project's own code. They are copied unmodified from public AWS repositories that are licensed under the Apache License, Version 2.0. The full licence text is in `LICENSE-Apache-2.0.txt`. Each file's origin, commit and checksum are in `SOURCES.md`.

## Where the files came from

Nine of the ten templates in `stacks/` come from `aws-cloudformation/aws-cloudformation-templates` at commit `a0f43bc6d20813052892546f445037cf84c75b54`, fetched from `https://raw.githubusercontent.com/aws-cloudformation/aws-cloudformation-templates/a0f43bc6d20813052892546f445037cf84c75b54/<path>`.

One, `sam-dotnet8-s3`, comes from `aws/aws-sam-cli-app-templates` at commit `db18bc9832f83ea519065b7e7ae24840d04c5a99`, fetched from `https://raw.githubusercontent.com/aws/aws-sam-cli-app-templates/db18bc9832f83ea519065b7e7ae24840d04c5a99/<path>`.

`LICENSE-Apache-2.0.txt` is the file `LICENSE.txt` from the CloudFormation repository and commit (the path `LICENSE` does not exist there). It is the standard Apache-2.0 text. The SAM repository's `LICENSE` is the same text without the appendix, so it is covered by this file and is not stored a second time.

## Copyright lines found in the repositories

From `NOTICE.txt` in `aws-cloudformation/aws-cloudformation-templates` at the commit above:

```
AWS CloudFormation Sample Templates
Copyright 2015 Amazon.com, Inc. or its affiliates. All Rights Reserved.
```

From `NOTICE` in `aws/aws-sam-cli-app-templates` at commit `db18bc9832f83ea519065b7e7ae24840d04c5a99`:

```
Copyright 2019 Amazon.com, Inc. or its affiliates. All Rights Reserved.
```

The first block applies to the nine CloudFormation templates and the second to `sam-dotnet8-s3`.

The licence files contain the placeholder line `Copyright [yyyy] [name of copyright owner]` from the Apache-2.0 appendix. That is licence boilerplate, not a copyright claim.

## No endorsement

Amazon Web Services and the owners of these repositories have not reviewed, endorsed or tested this project. The labels in `../labels/` are this project's own work.
