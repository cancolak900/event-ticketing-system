#!/usr/bin/env bash
# Deploys to AWS with the current AWS CLI login.
#   scripts/deploy.sh infra [auth data media server reminder]   create or update stacks (default: all)
#   scripts/deploy.sh app                                        build and start the committed code (HEAD) on the EC2 host
#   scripts/deploy.sh web                                        build the web app and publish it on CloudFront
# Optional, from the environment or .env, once their DNS records exist:
#   API_DOMAIN=api.example.com
#   WEB_DOMAIN=tickets.example.com and WEB_CERTIFICATE=<ARN of its certificate in us-east-1>, read by "infra media"
set -euo pipefail
cd "$(dirname "$0")/.."
for name in API_DOMAIN WEB_DOMAIN WEB_CERTIFICATE; do
  if [ -z "${!name:-}" ] && [ -f .env ]; then printf -v "$name" %s "$(sed -n "s/^$name=//p" .env)"; fi
done
export AWS_REGION=${AWS_REGION:-eu-central-1} AWS_PAGER=""

output() {
  aws cloudformation describe-stacks --stack-name "gise-$1" \
    --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue" --output text
}
stack() {
  local name=$1 started=$SECONDS; shift
  if [ "$name" = reminder ]; then
    sam deploy --stack-name gise-reminder --template-file infra/reminder.yaml --resolve-s3 --tags project=gise \
      --capabilities CAPABILITY_IAM --no-confirm-changeset --no-fail-on-empty-changeset "$@" >/dev/null
  else
    aws cloudformation deploy --stack-name "gise-$name" --template-file "infra/$name.yaml" --tags project=gise \
      --capabilities CAPABILITY_IAM --no-fail-on-empty-changeset "$@" >/dev/null
  fi
  echo "gise-$name ready after $((SECONDS - started))s"
}

infra() {
  local wanted=" ${*:-auth data media server reminder} " jobs=() job vpc
  # server and reminder read the outputs of the first three.
  for name in auth data media; do
    [[ $wanted == *" $name "* ]] || continue
    if [ "$name" = media ] && [ -n "${WEB_DOMAIN:-}" ]; then
      stack media --parameter-overrides WebDomain="$WEB_DOMAIN" WebCertificate="$WEB_CERTIFICATE" & jobs+=($!)
    else
      stack "$name" & jobs+=($!)
    fi
  done
  for job in ${jobs[@]+"${jobs[@]}"}; do wait "$job"; done
  jobs=()
  if [[ $wanted == *" server "* ]]; then
    vpc=$(aws ec2 describe-vpcs --filters Name=is-default,Values=true --query 'Vpcs[0].VpcId' --output text)
    stack server --parameter-overrides VpcId="$vpc" InstanceType="${INSTANCE_TYPE:-t3.small}" \
      CatalogTable="$(output data CatalogTableName)" NotificationTable="$(output data NotificationTableName)" \
      MediaBucket="$(output media MediaBucketName)" & jobs+=($!)
  fi
  if [[ $wanted == *" reminder "* ]]; then
    stack reminder --parameter-overrides NotificationTable="$(output data NotificationTableName)" & jobs+=($!)
  fi
  for job in ${jobs[@]+"${jobs[@]}"}; do wait "$job"; done
  echo "Web: $(output media WebUrl)   API host: $(output server PublicIp)"
}

app() {
  local version instance bucket ip work id status
  version=$(git rev-parse --short HEAD)
  instance=$(output server InstanceId); bucket=$(output server ReleaseBucketName); ip=$(output server PublicIp)
  work=$(mktemp -d); trap 'rm -rf "$work"' RETURN
  # The sslip.io name always points at the host, so the API has HTTPS even without a DNS record of our own.
  cat > "$work/settings.env" <<EOF
AWS_REGION=$AWS_REGION
COGNITO_USER_POOL_ID=$(output auth UserPoolId)
COGNITO_CLIENT_ID=$(output auth WebClientId)
CATALOG_TABLE=$(output data CatalogTableName)
NOTIFICATION_TABLE=$(output data NotificationTableName)
MEDIA_BUCKET=$(output media MediaBucketName)
WEB_URL=$(output media WebUrl)
DISTRIBUTION_URL=$(output media DistributionUrl)
CACHE_ENABLED=${CACHE_ENABLED:-true}
RATE_LIMIT_PER_MINUTE=${RATE_LIMIT_PER_MINUTE:-300}
API_HOSTS=${API_DOMAIN:+$API_DOMAIN, }${ip//./-}.sslip.io
EOF
  git archive --format=tgz --add-file="$work/settings.env" -o "$work/release.tgz" HEAD \
    services gateway monitoring scripts docker-compose.prod.yml
  aws s3 cp --quiet "$work/release.tgz" "s3://$bucket/$version.tgz"
  id=$(aws ssm send-command --instance-ids "$instance" --document-name AWS-RunShellScript --comment "gise $version" \
    --parameters "{\"executionTimeout\":[\"900\"],\"commands\":[
      \"set -e; until [ -f /opt/gise/.ready ]; do sleep 5; done\",
      \"rm -rf /opt/gise/new; mkdir -p /opt/gise/new; aws s3 cp --quiet s3://$bucket/$version.tgz /tmp/release.tgz\",
      \"tar -xzf /tmp/release.tgz -C /opt/gise/new; rm -rf /opt/gise/previous\",
      \"if [ -d /opt/gise/current ]; then mv /opt/gise/current /opt/gise/previous; fi; mv /opt/gise/new /opt/gise/current\",
      \"bash /opt/gise/current/scripts/host-deploy.sh 2>&1\"]}" --query Command.CommandId --output text)
  echo "Deploying $version (command $id)"
  while :; do
    sleep 5
    status=$(aws ssm get-command-invocation --command-id "$id" --instance-id "$instance" --query Status --output text)
    case $status in Pending|InProgress|Delayed) ;; *) break ;; esac
  done
  aws ssm get-command-invocation --command-id "$id" --instance-id "$instance" --query StandardOutputContent --output text | tail -40
  echo "$status  https://${ip//./-}.sslip.io"
  [ "$status" = Success ]
}

web() {
  local ip bucket
  ip=$(output server PublicIp); bucket=$(output media WebBucketName)
  (
    cd web
    npm ci --no-audit --no-fund --silent
    VITE_API_URL="https://${API_DOMAIN:-${ip//./-}.sslip.io}/api/v1" VITE_COGNITO_USER_POOL_ID=$(output auth UserPoolId) \
      VITE_COGNITO_CLIENT_ID=$(output auth WebClientId) npm run --silent build
  )
  # File names in assets/ change with their content, so browsers may keep them. The page itself is always checked.
  aws s3 sync --quiet web/dist/assets "s3://$bucket/assets" --cache-control "public,max-age=31536000,immutable"
  aws s3 sync --quiet web/dist "s3://$bucket" --exclude "assets/*" --cache-control "no-cache"
  aws cloudfront create-invalidation --distribution-id "$(output media DistributionId)" --paths /index.html /favicon.svg >/dev/null
  echo "Published  $(output media WebUrl)"
}

case "${1:-}" in infra) shift; infra "$@" ;; app) app ;; web) web ;; *) sed -n '2,8p' "$0"; exit 1 ;; esac
