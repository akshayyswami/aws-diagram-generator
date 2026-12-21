# Renders docs/img/demo.gif with vhs (https://github.com/charmbracelet/vhs).
#
# From a clone, with `aws-diagram-generator` on PATH (uv tool install aws-diagram-generator):
#   REPO="$PWD" vhs docs/demo.tape
#
# The two templates are copied from evals/fixtures into a scratch folder out of sight, so the
# commands on screen are the ones a user types. Both are public or fabricated: the development
# stack `ecs-fargate-private-vpc` (Apache-2.0, see evals/fixtures/NOTICE.md) and the fabricated
# fault `frame-name-clash`. The output on screen is whatever the installed command prints.

Output docs/img/demo.gif

Set Shell "bash"
Set FontSize 16
Set Width 960
Set Height 280
Set Padding 20
Set TypingSpeed 35ms

Hide
Type `export PS1='$ '; cd "$(mktemp -d)"; cp "$REPO/evals/fixtures/stacks/ecs-fargate-private-vpc.yaml" "$REPO/evals/fixtures/faults/frame-name-clash.yaml" .; clear`
Enter
Show

Type "aws-diagram-generator draw ecs-fargate-private-vpc.yaml -o demo.drawio"
Sleep 400ms
Enter
Sleep 3s

Type "aws-diagram-generator draw frame-name-clash.yaml -o clash.drawio"
Sleep 400ms
Enter
Sleep 3s

Type "ls *.drawio"
Sleep 400ms
Enter
Sleep 3s
