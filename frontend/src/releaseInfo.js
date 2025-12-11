const fs = require('fs');
const path = require('path');
const { execSync } = require('child_process');

const execSyncWrapper = (command, silent = false) => {
  try {
    return execSync(command, { stdio: 'pipe' }).toString().trim();
  } catch (error) {
    if (!silent) throw error;
  }
  return null;
};

const main = () => {
  const releaseName = process.env.RELEASE_NAME;
  const gitBranch =
    process.env.GIT_BRANCH || execSyncWrapper('git rev-parse --abbrev-ref HEAD', !!releaseName);
  const gitCommitHash =
    process.env.GIT_COMMIT_HASH || execSyncWrapper('git rev-parse --short=7 HEAD', !!releaseName);
  const release = releaseName || `${gitBranch}-${gitCommitHash}`.replace(/\//g, '-');

  const obj = {
    gitBranch,
    gitCommitHash,
    release,
  };

  const filePath = path.resolve('src', 'generatedReleaseInfo.json');
  const fileContents = JSON.stringify(obj, null, 2);

  fs.writeFileSync(filePath, fileContents);
  console.log(`Wrote the following contents to ${filePath}\n${fileContents}`);
};

main();
