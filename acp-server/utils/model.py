from azure.identity import get_bearer_token_provider
from azure.identity import DefaultAzureCredential
from langchain_openai import AzureChatOpenAI
import os

credential = get_bearer_token_provider(DefaultAzureCredential(),
                                               "https://cognitiveservices.azure.com/.default"
                                               )

# Instantiate model object
llm = AzureChatOpenAI(azure_ad_token_provider=credential,
                      azure_deployment=os.getenv('AZURE_OPENAI_DEPLOYMENT'),
                      )