### How to use HTTP Client

* This client only works on pro version of Jetbrains products
* In case of local testing, server on local development must be running
    * https://api.mytrafficdata2.dcdev should be up
* In case of testing on AWS testing organization or development organization with non-default credentials, create
  a `http-client.private.env.json` file in this folder and add passwords.
    * Do not use sensitive data in base `http-client.env.json` file.
* All files are set up as much as possible to run from first request to last without any interaction needed.
* Make sure to run the request ini `_login.rest` before running any other call.
* Create a file `playground.rest` to perform custom requests. It has been git-ignored already.
