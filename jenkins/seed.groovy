import jenkins.model.Jenkins
import hudson.security.HudsonPrivateSecurityRealm
import hudson.security.FullControlOnceLoggedInAuthorizationStrategy
import org.jenkinsci.plugins.workflow.job.WorkflowJob
import org.jenkinsci.plugins.workflow.cps.CpsFlowDefinition

def jenkins = Jenkins.get()
// Restored JENKINS_HOME already contains configuration, users and build history.
if (jenkins.getItemByFullName('frontend-ci') != null) return
def password = System.getenv('LAB_PASSWORD')
if (!password) throw new IllegalStateException('Missing ephemeral lab password')
def realm = new HudsonPrivateSecurityRealm(false)
realm.createAccount('lab', password)
jenkins.setSecurityRealm(realm)
def auth = new FullControlOnceLoggedInAuthorizationStrategy()
auth.setAllowAnonymousRead(false)
jenkins.setAuthorizationStrategy(auth)
jenkins.setNumExecutors(1)
def job = jenkins.createProject(WorkflowJob, 'frontend-ci')
job.setDefinition(new CpsFlowDefinition(new File('/opt/lab/Jenkinsfile').text, true))
job.save()
jenkins.save()
job.scheduleBuild2(0)
