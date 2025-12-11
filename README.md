# myTD2 #

### What is this repository for? ###

mytd2 is a relaunch of mytrafficdata.com.

### Development

##### Prerequisites

`docker-compose` uses [traefik](https://doc.traefik.io/traefik/) for service routing and SSL termination for all 
web services. Therefore: 
* Routing is configured for `mytrafficdata2.dcdev` by default. You can change the domain by providing the 
`ENTRYPOINT_HOST` environment variable (for example by using a local .env file). 
* Make sure the domain and the subdomains are routed to your local loopback interface. Either use a DNS service 
like [dnsmasq](https://thekelleys.org.uk/dnsmasq/doc.html) or [DNSAgent](https://github.com/stackia/DNSAgent) or edit the [`hosts`](https://en.wikipedia.org/wiki/Hosts_(file)) file directly:
   ```
  127.0.0.1				mytrafficdata2.dcdev
  127.0.0.1				api.mytrafficdata2.dcdev
  127.0.0.1				admin.mytrafficdata2.dcdev
  127.0.0.1				traefik.mytrafficdata2.dcdev
  127.0.0.1				tus.mytrafficdata2.dcdev  
  127.0.0.1				grafana.mytrafficdata2.dcdev
  127.0.0.1				revpro.mytrafficdata2.dcdev
  127.0.0.1				influx.mytrafficdata2.dcdev
    ```
* Create certificates for traefik, e.g. (using [mkcert](https://github.com/FiloSottile/mkcert)):
  ```
  # Make sure `mkcert -install` has been called before
  cd ./dockerservices/traefik/certs/
  mkcert -cert-file local-cert.pem -key-file local-key.pem mytrafficdata2.dcdev "*.mytrafficdata2.dcdev"
  ```

##### Setup up development environment

    make

##### Run (development servers)

    make run

##### Run tests

    make test
    
##### Run with local stack
[Localstack](https://github.com/localstack/localstack) is a cloud service emulator for AWS services. Due to some flaws 
at the time of writing the application does not use it by default, but a special `make` command exists for it:

    make run-aws 

###### docker-compose.override.yml
Use `docker-compose.override.yml` to override compose settings locally.

###### Default Port
Traefik listens on port 443 (and 8080 for the WebUI) by default. You can change the port by providing 
the `ENTRYPOINT_PORT` / `TRAEFIK_WEB_UI_PORT` environment variables to docker-compose (for example by using a 
local [`.env`](https://docs.docker.com/compose/environment-variables/#the-env-file) file).

###### Access application

* Default username: sales@datacollect.com
* Default password: datacollect
* 
* Frontend: https://mytrafficdata2.dcdev
* API: https://api.mytrafficdata2.dcdev
* Admin: https://admin.mytrafficdata2.dcdev
* Grafana: https://grafana.mytrafficdata2.dcdev
* Reverse proxy: https://revpro.mytrafficdata2.dcdev
* InfluxDBv2: https://influx.mytrafficdata2.dcdev



### Release & Deployment
The docker images are pushed to AWS ECR and deployed as AWS ECS services.
For more information see the [deploy/aws-ecs/README.md](deploy/aws-ecs/README.md).

##### Release
    make release

##### Deployment
    make deploy

### Misc

##### Swagger UI

Accessing the API application root URL (`/`) launches [Swagger UI](https://swagger.io/tools/swagger-ui/).  
Swagger UI lists all public endpoints by default. In order to list all available endpoints you need to login using the 
"Authorize" button. Just drop a valid token from the token endpoint with the prefix "Bearer" into the input field. 
For example:
    
    Bearer eyJ0eXAiOiJKV1QiLCJhbGciOiJIUzI1NiJ9.eyJleHAiOjE1NjU4Njg0NTQsIm9yaWdfaWF0IjoxNTY1NzgyMDU0LCJ1c2VyX2lkIjoxLCJvcmdhX2lkIjoyLCJlbWFpbCI6ImJ1ZXR0Z2VuYmFjaEBkYXRhY29sbGVjdC5jb20iLCJpc19zdXBlcnVzZXIiOnRydWUsImlzX2Rpc3RyaWJ1dG9yIjp0cnVlLCJ0eiI6IkV1cm9wZS9CZXJsaW4ifQ.5S71Wauol5uNou2I2HxkeOunGP8ro_8X7h2_NNJO1Ck

##### Environment variables

There are several environment variables to control the application behaviour.

@TODO: Create complete list of existing environment variables.

##### Log SQL Queries to console
Use  `LOG_SQL_QUERIES: "True"` to log SQL queries to console.


### Contributing

@TODO: coding conventions for python projects

@TODO: coding conventions for Django projects

@TODO: coding conventions for DRF projects

##### Design Decisions (TODO: arc42 template)

* Avoid nesting of resources (except when the sub resource is a true aggregate item in context of DDD)
  * for example avoid `/organizations/:organizationId/users/:userId` 
  * to access the users explicitly use the root resource instead which
    * should provide some kind of filter mechanism: `/users/:userId?organization=organizationId`
    * should be linked via HATEOAS from the `/organizations` resource 
  * for the pros and cons of this approach see this great article:
  https://www.moesif.com/blog/technical/api-design/REST-API-Design-Best-Practices-for-Sub-and-Nested-Resources/
  * in our example one major advantage is avoiding redundancy, especially avoiding redundancy in code. Since 
  the `/users` root endpoint has to exist in any case (for example for superusers who want to list all users in 
  the system) the `users` resource is not a true aggregate item and as such should be designed as a root resource.
    * (in our example there might be an alternative approach which even might suit better: designing different 
    endpoints for different roles. That means we could design a `/users/` root resource that is only accessible 
    for a superuser and design a sub resource `/organizations/:organizationId/users/` for all other users. 
    In general this approch might be less confusing since it also avoids using different serializers for the same 
    resource and thus different representations or parameters depending on who is accessing the resource. 
    However, the root resource approach is currently already implemented.)
