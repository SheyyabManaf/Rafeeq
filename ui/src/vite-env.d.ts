/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_BACKEND_URL: string;
  readonly VITE_CORE_URL: string;
  readonly VITE_GRAPH_ID: string;
  readonly VITE_LANGSMITH_APIKEY: string;
  readonly VITE_AUTH_CLIENT_ID: string;
  readonly VITE_AUTH_TENANT_ID: string;
  readonly VITE_AUTH_REDIRECT: string;
  readonly VITE_BUILD_NUMBER?: string;
  readonly VITE_BUILD_DATE?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}

// src/types/pdfmake.d.ts
declare module 'pdfmake/build/pdfmake' {
  const pdfMake: any;
  export default pdfMake;
}

declare module 'pdfmake/build/vfs_fonts' {
  const pdfFonts: any;
  export default pdfFonts;
}
