import type { CapacitorConfig } from '@capacitor/cli';

const config: CapacitorConfig = {
  appId: 'com.regionalplanning.campo',
  appName: 'Regional Planning Campo',
  webDir: 'dist/frontend-angular/browser',
  server: {
    androidScheme: 'https',
    cleartext: true,
  },
  android: {
    allowMixedContent: true,
  },
};

export default config;
