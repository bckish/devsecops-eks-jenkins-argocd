FROM node:22-bookworm-slim AS node
FROM jenkins/jenkins:2.580.3-jdk21
COPY --from=node /usr/local/ /usr/local/
RUN jenkins-plugin-cli --plugins workflow-aggregator:608.v67378e9d3db_1
COPY --chown=jenkins:jenkins jenkins/seed.groovy /usr/share/jenkins/ref/init.groovy.d/seed.groovy
COPY --chown=jenkins:jenkins Jenkinsfile /opt/lab/Jenkinsfile
COPY --chown=jenkins:jenkins services/checkout/ /opt/lab-checkout/
