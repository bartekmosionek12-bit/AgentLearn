#!/bin/sh
set -eu
mkdir /tmp/validate
cp /input/*.tf /tmp/validate/
cd /tmp/validate
terraform init -backend=false -input=false -no-color
terraform fmt -check -diff
terraform validate -json
