#!/usr/bin/env bash
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
prefix="jenkins-recovery-$(date +%s)-$$"
source="$prefix-source"; restored="$prefix-restored"; archive="$prefix-archive"
source_volume="$source-home"; restored_volume="$restored-home"
password=$(openssl rand -hex 24)
cleanup(){ docker rm -f "$source" "$restored" >/dev/null 2>&1 || true; docker volume rm "$source_volume" "$restored_volume" "$archive" >/dev/null 2>&1 || true; }
trap cleanup EXIT
docker build -f "$root/jenkins/Dockerfile" -t fintech-jenkins:local "$root"
docker volume create "$source_volume" >/dev/null
docker volume create "$restored_volume" >/dev/null
docker volume create "$archive" >/dev/null
start(){ docker run -d --name "$1" -v "$2:/var/jenkins_home" -e LAB_PASSWORD="$password" -e JAVA_OPTS=-Djenkins.install.runSetupWizard=false -e JENKINS_OPTS=--httpListenAddress=127.0.0.1 fintech-jenkins:local >/dev/null; }
api(){ docker exec "$1" curl --fail --silent --user "lab:$password" "http://127.0.0.1:8080/$2"; }
wait_for_build(){
  local result
  for _ in $(seq 1 180); do
    result=$(api "$1" 'job/frontend-ci/lastBuild/api/json?tree=number,building,result' 2>/dev/null || true)
    if [[ $result == *'"building":false'* && $result == *'"result":"SUCCESS"'* && $result == *'"number":1'* ]]; then return; fi
    sleep 2
  done
  echo 'Timed out waiting for build #1 SUCCESS' >&2; return 1
}
digest(){ api "$1" 'job/frontend-ci/lastSuccessfulBuild/artifact/dist/index.html' | shasum -a 256 | cut -d' ' -f1; }
start "$source" "$source_volume"
wait_for_build "$source"
before=$(digest "$source")
docker stop "$source" >/dev/null
docker run --rm -v "$source_volume:/source:ro" -v "$archive:/archive" busybox:1.37 sh -ec 'cd /source; tar -czf /archive/jenkins.tar.gz .; cd /archive; sha256sum jenkins.tar.gz > jenkins.sha256'
docker run --rm -v "$restored_volume:/restore" -v "$archive:/archive:ro" busybox:1.37 sh -ec 'cd /archive; sha256sum -c jenkins.sha256; tar -xzf jenkins.tar.gz -C /restore'
start "$restored" "$restored_volume"
wait_for_build "$restored"
test "$(digest "$restored")" = "$before"
echo 'PASS: cold backup restored Jenkins build #1, authentication and identical archived artifact to a separate volume'
