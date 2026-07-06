import os
import sys

# Set up mock environment variables BEFORE any imports
# This must happen before importing any modules that check these variables
env_vars = {
    'TENANT_ID': 'test-tenant-id',
    'CLIENT_ID': 'test-client-id',
    'BLOB_ACCOUNT_URL': 'https://teststorage.blob.core.windows.net/',
    'AZURE_TRANSLATION_ENDPOINT': 'https://test-translation.cognitiveservices.azure.com/',
    'AZURE_DOC_ENDPOINT': 'https://test-documentintelligence.cognitiveservices.azure.com/',
    'BLOB_CONNECTION_STRING': 'DefaultEndpointsProtocol=https;AccountName=test;AccountKey=test;EndpointSuffix=core.windows.net'
}

for key, value in env_vars.items():
    if key not in os.environ:
        os.environ[key] = value

# Add the core directory to the Python path
core_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if core_dir not in sys.path:
    sys.path.insert(0, core_dir)
