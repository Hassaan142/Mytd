#!/usr/bin/env bash

# DISCLAIMER:
# Batch requires the Pro version of LocalStack.
# It fails entirely, if used with the LocalStack Community edition.
# Please note that this script has not been tested at all, since the author has no pro edition available.

set -x

echo "installing jq"
apt update && apt install -y jq

role_output=$(awslocal iam create-role \
  --role-name mytd2-importing-and-counting-role  \
  --assume-role-policy-document "{}")

role_arn=$(echo "$role_output" | jq -r '.Role.Arn')

compute_env_output=$(awslocal batch create-compute-environment \
  --compute-environment-name mytd2-importing-and-counting-env \
  --type UNMANAGED \
  --service-role "$role_arn")

compute_env_arn=$(echo "$compute_env_output" | jq -r '.computeEnvironmentArn')

awslocal batch create-job-queue \
    --job-queue-name ArgosImportJobQueue \
    --priority 1 \
    --compute-environment-order order=0,computeEnvironment="$compute_env_arn" \
    --state ENABLED

job_type_values=("Import" "SplitImport" "MergeImport")

for job_type in "${job_type_values[@]}"; do
  job_def_name="-Argos${job_type}JobContainer"

  case $job_type in
      "Import")
          command='["python","manage.py","importargosmeasurementfilefromtusd","Ref::tusd_file","--user-id","Ref::user_id","--measuring-site-id","Ref::measuring_site_id"]'
          ;;
      "SplitImport")
          command='["python","manage.py","importargosmeasurementfilefromtusd","Ref::tusd_file","--user-id","Ref::user_id","--measuring-site-id","Ref::measuring_site_id","--timelines-json-dict","Ref::timelines_json_dict"]'
          ;;
      "MergeImport")
          command='["python","manage.py","importargosmeasurementfilefromtusd","Ref::tusd_file","--user-id","Ref::user_id","--measuring-site-id","Ref::measuring_site_id","--merge-with","Ref::merge_with_tusd_file"]'
          ;;
  esac

  awslocal batch register-job-definition \
      --job-definition-name "$job_def_name" \
      --type container \
      --container-properties "{'image':'mytrafficdata2/app','vcpus':1,'memory':1024,'command':$command}"
done

set +x
