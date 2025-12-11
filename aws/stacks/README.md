# Mytd2 Deploy Project V2

## Contains

### Argos Permanent Stack

Deployment stack required to perform the following operations within the application space.

- Receive raw messages from IoT Core
- Run lambda function to count passages from the raw messages
- Send output data to an output stream

## Dev Setup

### Python Environment

- Create a virtual env ".venv" inside the root folder
- Activate the environment
- Install requirements.txt and requirements-dev.txt file

### CDK Cli

We use localized package.json installation to further make the deployment experience and result consistent. You can skip
the localized installation and use your global aws-cdk cli instead

- Install node packages

```sell
yarn install
```

**Warning:** Make sure to consistently use one package manager to install aws-cdk. Installing with both managers often
causes confusions with version compatibility between aws-cdk and python aws-cdk-lib package depending on which aws-cdk
cli package is being used.

## Important Notes for using CDK Cli

- From this point onwards, **always mention the aws profile and target environment** where the cdk command should apply.
    - To define aws profile use `AWS_PROFILE` env variable
    - To define target environment use `TARGET_ENVIRONMENT` env variable
        - Possible values are `dev`, `test`, and `prod`
    - **Recommended:** Define these values when running the cdk command so it is always correct. Leaving these env
      variables in a .env file is dangerous
        - Linux shell example:
          ```shell
          AWS_PROFILE=mytd2-dev TARGET_ENVIRONMENT=dev yarn cdk diff
          ```
        - Windows powershell example:
          ```shell
          powershell.exe -c {$env:AWS_PROFILE="mytd2-dev"; $env:TARGET_ENVIRONMENT="dev"; yarn cdk diff}
          ```
- Make sure that environment do not contain overridden `AWS_ACCESS_KEY_ID`
  and `AWS_SECRET_ACCESS_KEY` environment variables or the profile will be overridden and errors will be raised in cdk
  commands

## First Time CDK Setup

- If deploying for the first time in an AWS account, make sure to run cdk bootstrap to prepare the AWS account to accept
  CDK deployments
    - Linux
      ```shell
      AWS_PROFILE=mytd2-dev TARGET_ENVIRONMENT=dev yarn cdk bootstrap
      ```
    - Windows
      ```shell
      powershell.exe -c {$env:AWS_PROFILE="mytd2-dev"; $env:TARGET_ENVIRONMENT="dev"; yarn cdk bootstrap}
      ```

## Multi-Stacking Structure

This CDK project contains multiple stacks. You don't necessarily need to deploy all stacks at once, just define the
stack you want to deploy using the method recommended by cdk devs.

- Linux
  ```shell
  AWS_PROFILE=mytd2-dev TARGET_ENVIRONMENT=dev yarn cdk deploy ArgosPermanentStack
  ```
- Windows
  ```shell
  powershell.exe -c {$env:AWS_PROFILE="mytd2-dev"; $env:TARGET_ENVIRONMENT="dev"; yarn cdk deploy ArgosPermanentStack}
  ```

## Deploying

- Activate virtual env
- Deploy to dev environment
    - Linux
      ```shell
      AWS_PROFILE=mytd2-dev TARGET_ENVIRONMENT=dev yarn cdk deploy
      ```
    - Windows
      ```shell
      powershell.exe -c {$env:AWS_PROFILE="mytd2-dev"; $env:TARGET_ENVIRONMENT="dev"; yarn cdk deploy}
      ```

- Deploy to test environment
    - Linux
      ```shell
      AWS_PROFILE=mytd2-test AP_TARGET_ENVIRONMENT=test yarn cdk deploy
      ```
    - Windows
      ```shell
      powershell.exe -c {$env:AWS_PROFILE="mytd2-test"; $env:AP_TARGET_ENVIRONMENT="test"; yarn cdk deploy}
      ```

- Deploy to prod environment
    - Linux
      ```shell
      AWS_PROFILE=mytd2-prod AP_TARGET_ENVIRONMENT=prod yarn cdk deploy
      ```
    - Windows
      ```shell
      powershell.exe -c {$env:AWS_PROFILE="mytd2-prod"; $env:AP_TARGET_ENVIRONMENT="prod"; yarn cdk deploy}
      ```

### Overriding dependencies

Default depencencies of stacks can be overridden using the `-e` or `--exclusive` command line argument while running the
deploy command.

### Helpful Commands

- Deploy to test env in one command
    - Linux
      ```shell
      AWS_PROFILE=mytd2-test AP_TARGET_ENVIRONMENT=test yarn cdk deploy EC2TestStack AwsBatchArgosImportStack --require-approval=never
      ```
    - Windows
      ```shell
      powershell.exe -c {$env:AWS_PROFILE="mytd2-test"; $env:TARGET_ENVIRONMENT="test"; yarn cdk deploy EC2TestStack AwsBatchArgosImportStack --require-approval=never }
      ```
- Deploy to Dev env in one command
    - Linux
      ```shell
      AWS_PROFILE=mytd2-dev AP_TARGET_ENVIRONMENT=dev yarn cdk deploy
      ```
    - Windows
      ```shell
      powershell.exe -c {$env:AWS_PROFILE="mytd2-dev"; $env:TARGET_ENVIRONMENT="dev"; yarn cdk deploy EC2TestStack --require-approval=never }
      ```
