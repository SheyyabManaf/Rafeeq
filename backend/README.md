# Rafeeq Backend API
[![Build Status](https://dev.azure.com/Enterprise-Technology-Services-Analytics/Rafeeq%202.0/_apis/build/status%2Fbackend%20(Build%20and%20Push%20Server)?branchName=main)](https://dev.azure.com/Enterprise-Technology-Services-Analytics/Rafeeq%202.0/_build/latest?definitionId=39&branchName=main)

# Setup
Install dependencies:
To run the agent you will first need to create a virtual environment by running the following command in terminal at the root directory level.
```bash
python -m venv .venv
```


Next, install the required packages (assuming you're in root dir level)
```bash
pip install -r requirements.txt
```


Next, copy the `example.env` file, and set the necessary environment variables:
```bash
cp example.env .env
```


Only **AZURE_CLIENT_SECRET** is required.  You can get this secret by installing [azure-cli](https://learn.microsoft.com/en-us/cli/azure/install-azure-cli-windows?pivots=winget) and running the following command.
```bash
az keyvault secret show --vault-name <keyvault-dev> --name sandbox-team-secret
```
When running this command you'll may be asked to select a subscription.  If so, select 'GIS CloudCoE Sandbox'.  The command will return a json file find the 'value' key and add that string in the .env file for the **AZURE_CLIENT_SECRET** 

## Run Rafeeq Backend
JFrog artifactory is the container repository 
used for rafeeq agent images. Users should have access to JFrog Artifactory  by default but will need to be added to 
CWS groups to access rafeeq agent image repos - they're private. To be added to CWS group please contact 
@Edgar Palacios .

Pull the server api image from the stratum team private artifactory by running the following command in terminal at the 
root directory.
```bash
docker pull your-registry.example.com/stratum/app/backend:latest
```

```bash
docker push your-registry.example.com/stratum/app/backend:latest
```

### Build api server image
Only run this command if you cannot pull the server image from artifactory.  This command will build the server image
on your local machine.
```bash
docker build --platform=linux/amd64 -t your-registry.example.com/stratum/app/backend:latest .
```

```bash
docker run --name backend -p 8081:8081 --env-file=~/projects/az-envs/.app-nonprod your-registry.example.com/stratum/app/backend:latest
```

### Run docker server
Creat docker network
```bash
docker network create app
```

Create app
```bash
docker compose -p app up
```