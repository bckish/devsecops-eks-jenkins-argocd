pipeline {
    agent any
    options { skipDefaultCheckout(); disableConcurrentBuilds(); timeout(time: 10, unit: 'MINUTES') }
    stages {
        stage('Prepare') {
            steps { sh 'cp -R /opt/lab-checkout/. . && npm ci' }
        }
        stage('Verify') {
            steps { sh 'npm audit --audit-level=high && npm test' }
        }
        stage('Build') {
            steps { sh 'npm run build' }
        }
        stage('Archive') {
            steps { archiveArtifacts artifacts: 'dist/**', fingerprint: true }
        }
    }
}
