/*
 * Copyright (c) Microsoft Corporation. All rights reserved.
 * Licensed under the MIT License.
 */

import { LogLevel } from "@azure/msal-browser";

/**
 * Configuration object to be passed to MSAL instance on creation.
 * For a full list of MSAL.js configuration parameters, visit:
 * https://github.com/AzureAD/microsoft-authentication-library-for-js/blob/dev/lib/msal-browser/docs/configuration.md
 */

export const msalConfig = {
  auth: {
    clientId: import.meta.env.VITE_AUTH_CLIENT_ID,
    authority: `https://login.microsoftonline.com/${import.meta.env.VITE_AUTH_TENANT_ID}`,
    redirectUri: import.meta.env.VITE_AUTH_REDIRECT,
    postLogoutRedirectUri: "/", // Indicates the page to navigate after logout.
    navigateToLoginRequestUrl: false, // If "true", will navigate back to the original request location before processing the auth code response.
  },
  cache: {
    cacheLocation: "localStorage", // This configures where your cache will be stored
    storeAuthStateInCookie: false, // Set this to "true" if you are having issues on IE11 or Edge
  },
  system: {
    loggerOptions: {
      loggerCallback: (level: any, message: any, containsPii: any) => {
        if (containsPii) {
          return;
        }
        switch (level) {
          case LogLevel.Error:
            console.error(message);
            return;
          case LogLevel.Info:
            // console.info(message);
            return;
          case LogLevel.Verbose:
            console.debug(message);
            return;
          case LogLevel.Warning:
            console.warn(message);
            return;
          default:
            return;
        }
      },
    },
  },
};

/**
 * Scopes you add here will be prompted for user consent during sign-in.
 * By default, MSAL.js will add OIDC scopes (openid, profile, email) to any login request.
 * For more information about OIDC scopes, visit:
 * https://docs.microsoft.com/en-us/azure/active-directory/develop/v2-permissions-and-consent#openid-connect-scopes
 */
export const userReadScopes = {
  scopes: ["User.Read"],
};

export const coreApiScopes = import.meta.env.VITE_CORE_API_SCOPES
  ? import.meta.env.VITE_CORE_API_SCOPES.split(",")
  : [
      "api://111ce561-3ab7-4be6-b2f1-d2b988876673/users.read",
      "api://111ce561-3ab7-4be6-b2f1-d2b988876673/Admin.read",
    ];

export const backendApiScopes = import.meta.env.VITE_BACKEND_API_SCOPES
  ? import.meta.env.VITE_BACKEND_API_SCOPES.split(",")
  : [
      // EXPOSED BACKEND API
      "api://a564c361-35e2-4d08-8bd8-dfc105a9cfd6/users.read",
      "api://a564c361-35e2-4d08-8bd8-dfc105a9cfd6/Admin.read",
    ];


export const extraScopes = [...coreApiScopes, ...backendApiScopes, ...userReadScopes.scopes];
/**
 * Add here the scopes to request when obtaining an access token for MS Graph API. For more information, see:
 * https://github.com/AzureAD/microsoft-authentication-library-for-js/blob/dev/lib/msal-browser/docs/resources-and-scopes.md
 */
export const graphConfig = {
  graphMeEndpoint: "https://graph.microsoft.com/v1.0/me",
};
