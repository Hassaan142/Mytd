# myTD2 AWS Deploy #

### Perquisites
For publishing and deploying to AWS make sure AWS credentials are set via environment variables:
* AWS_ACCESS_KEY_ID
* AWS_SECRET_ACCESS_KEY
* AWS_DEFAULT_REGION

### Publish docker image to AWS ECR
    make publish

### Deploy services to AWS ECS
    make deploy
Note that the services need to exist before they can be deployed. 
This can be partially done by calling the `create` target before.

##### Dry-Run
    make deploy-dry
    
##### Deploy services separately
    make deploy-api-service
    make deploy-admin-service
    make deploy-celery-service
    make deploy-celery-beat-service
    
### Create AWS ECS services 
    make create
This command creates the ECS services from the task definitions in the `src` folder 
and the settings provided in `deploy.conf.env`. Note that this command does also 
create dependent AWS infrastructure like a load balancer, the services groups 
and so on. However, not all infrastructure is created. Some things need to be set 
up up manually beforehand:
* the VPC should exist
* the subnets (including necessary NAT / internet gateways and routing tables) for the load balancer and the services should exist (see: https://docs.aws.amazon.com/AmazonECS/latest/developerguide/create-public-private-vpc.html)
* the SSL certificate for the domain configured in `deploy.conf.env` should exist

##### Dry-Run
    make create-dry
    
##### Create services separately
    make create-api-service
    make create-admin-service
    make create-celery-service
    make create-celery-beat-service
