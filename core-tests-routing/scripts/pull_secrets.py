#!/usr/bin/env python3
import argparse
import os
import subprocess
import sys


def get_secret_from_kv(vault_name, secret_name):
    """Fetch a secret from Azure Key Vault using Azure CLI."""
    try:
        # Construct the Azure CLI command to show a secret
        cmd = [
            "az", "keyvault", "secret", "show",
            "--vault-name", vault_name,
            "--name", secret_name,
            "--query", "value",
            "-o", "tsv"
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, check=True)
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f"Error fetching secret '{secret_name}' from vault '{vault_name}': {e.stderr.strip()}")
        return None


def main():
    parser = argparse.ArgumentParser(
        description="Pull secrets from Azure Key Vault and store them in a local .env file.")
    parser.add_argument("--vault", nargs="+", default=["<keyvault-dev>"],
                        help="The name(s) of the Azure Key Vault(s). Can specify multiple.")
    parser.add_argument("--env-file", default="../.env", help="The path to the local .env file to create or update.")
    parser.add_argument("--template", default="../example.env",
                        help="The path to the template .env file to use if .env doesn't exist.")
    args = parser.parse_args()

    # Define secrets to pull from the Key Vault
    # Mapping of local .env key to a tuple of (vault_name_or_None, secret_name)
    # If vault_name is None, it will try the vaults provided via --vault in order.
    secrets_mapping = {
        "CLIENT_SECRET": ("<keyvault-dev>", "core-client-secret"),
        "AZURE_CLIENT_SECRET": ("<keyvault-dev>", "<team-secret-name>"),
        "GCP_VERTEX_KEY": ("<keyvault-dev>", "gcp-vertex-key"),
        "BLOB_CONNECTION_STRING": ("<keyvault-dev>", "blobconnstring"),
        "APPLICATIONINSIGHTS_CONNECTION_STRING": ("<core-api-keyvault>", "appinsightsconnstring"),
        "ENCRYPTION_SECRET_KEY": ("<keyvault-dev>", "encryption-secret"),
        "SENDGRID_API_KEY": ("<core-api-keyvault>", "sendgridkey"),
        "LANGGRAPH_CLOUD_LICENSE_KEY": ("<keyvault-dev>", "langgraphcloudkey"),
    }

    # First, load base lines to preserve comments and spacing
    env_lines = []
    found_keys = set()
    source_file = args.env_file

    if not os.path.exists(args.env_file):
        if os.path.exists(args.template):
            print(f"'{args.env_file}' not found. Using template '{args.template}'.")
            source_file = args.template
        else:
            print(f"Error: Neither '{args.env_file}' nor template '{args.template}' exist.")
            sys.exit(1)

    with open(source_file, "r") as f:
        env_lines = f.readlines()

    vault_list = args.vault
    print(f"Pulling secrets from Azure Key Vault(s) '{', '.join(vault_list)}'...")
    updated_secrets = 0

    # Fetch all secret values first
    secret_values = {}
    for env_key, mapping_info in secrets_mapping.items():
        # Handle both (vault, name) and just "name" formats for backward compatibility if needed, 
        # though we've updated it to (vault, name) here.
        if isinstance(mapping_info, tuple):
            target_vault, kv_name = mapping_info
        else:
            target_vault, kv_name = None, mapping_info

        secret_value = None
        found_vault = None

        # If a specific vault is defined in the mapping, try only that one
        if target_vault:
            secret_value = get_secret_from_kv(target_vault, kv_name)
            if secret_value:
                found_vault = target_vault
        else:
            # Otherwise, try each vault from the command line in order
            for vault_name in vault_list:
                secret_value = get_secret_from_kv(vault_name, kv_name)
                if secret_value:
                    found_vault = vault_name
                    break

        if secret_value:
            secret_values[env_key] = secret_value
            print(f"  ✓ Pulled '{env_key}' from secret '{kv_name}' in vault '{found_vault}'")
        else:
            vault_info = f"vault '{target_vault}'" if target_vault else "any provided vault"
            print(f"  ✗ Failed to pull '{env_key}' ('{kv_name}') from {vault_info}")

    # Update existing lines
    new_lines = []
    for line in env_lines:
        stripped_line = line.strip()
        updated = False
        if stripped_line and not stripped_line.startswith("#") and "=" in stripped_line:
            key_part, value_part = line.split("=", 1)
            key = key_part.strip()
            if key in secret_values:
                # Keep any existing comments on the same line if possible
                comment = ""
                if " #" in value_part:
                    comment = " #" + value_part.split(" #", 1)[1]
                elif " #" not in value_part and "#" in value_part:
                    # simplistic check for comment at end of line
                    # we should be careful about # in values but usually env values don't have it unless quoted
                    # but since the script doesn't handle quoting well yet, we do our best
                    comment = " #" + value_part.split("#", 1)[1]

                new_lines.append(f"{key_part}={secret_values[key]}{comment.rstrip()}\n")
                found_keys.add(key)
                updated_secrets += 1
                updated = True

        if not updated:
            new_lines.append(line)

    # Write the updated data back to the .env file
    with open(args.env_file, "w") as f:
        f.writelines(new_lines)

    if source_file == args.template:
        print(f"\nSuccessfully created '{args.env_file}' from template with {updated_secrets} secrets.")
    else:
        print(f"\nSuccessfully updated {updated_secrets} secrets in '{args.env_file}'.")


if __name__ == "__main__":
    main()
