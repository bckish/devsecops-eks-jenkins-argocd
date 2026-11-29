#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
name="jenkins-lab-$(date +%s)-$$"
password=$(openssl rand -hex 24)
trap 'docker rm -fv "$name" >/dev/null 2>&1 || true' EXIT
docker build -f "$root/jenkins/Dockerfile" -t fintech-jenkins:local "$root"
docker run -d --name "$name" -e LAB_PASSWORD="$password" -e JAVA_OPTS=-Djenkins.install.runSetupWizard=false -e JENKINS_OPTS=--httpListenAddress=127.0.0.1 fintech-jenkins:local >/dev/null
api(){ docker exec "$name" curl --fail --silent --user "lab:$password" "http://127.0.0.1:8080/$1"; }
for _ in $(seq 1 180); do
  result=$(api 'job/frontend-ci/lastBuild/api/json?tree=building,result' 2>/dev/null || true)
  if [[ $result == *'"building":false'* ]]; then break; fi
  sleep 2
done
if [[ $result != *'"result":"SUCCESS"'* ]]; then api 'job/frontend-ci/lastBuild/consoleText' || true; echo 'Jenkins pipeline did not pass' >&2; exit 1; fi
api 'job/frontend-ci/lastSuccessfulBuild/artifact/dist/index.html' | grep -q '<html'
echo 'PASS: Jenkins pipeline audited, tested, built and archived the React frontend'
