// Runs inside node('built-in') on the Jenkins VM. Every stage uses the same workspace.
def step(String name, String job) {
  stage(name) { sh "bash ci/jenkins/scripts/release.sh ${name} ${job}" }
}

def release(String job, Map source) {
  // Files that changed since this job last succeeded decide whether it runs. Without a known commit it runs.
  String base = env.EDAI2_VERIFIED_BASE ?: source.GIT_PREVIOUS_SUCCESSFUL_COMMIT ?: ''
  boolean everything = env.EDAI2_FORCE_ALL || !base
  withEnv(["GIT_COMMIT=${source.GIT_COMMIT}", "RELEASE_BASE=${base}"]) {
    stage('select') {
      sh 'rm -rf reports artifacts && mkdir -p reports artifacts'
      sh everything ? ': > changed-paths.tsv' : 'git diff --name-status "$RELEASE_BASE...$GIT_COMMIT" > changed-paths.tsv'
      sh "uv run --frozen python ci/jenkins/scripts/select_jobs.py --changes-file changed-paths.tsv ${everything ? '--force-all' : ''} > selected-jobs.json"
    }
    if (!readFile('selected-jobs.json').contains("\"${job}\"")) {
      currentBuild.description = 'Skipped. No file of this job changed.'
      echo "${job} is not selected"
      return
    }
    try {
      step('test', job)
      step('build', job)
      step('scan', job)
      step('push', job)
      step('deploy', job)
      step('check', job)
    } finally {
      archiveArtifacts artifacts: 'reports/**', allowEmptyArchive: true
      sh 'rm -rf artifacts'
    }
  }
}

return this
