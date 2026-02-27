export const CONFIG = {
  projectName: 'openemr',
  domainName: 'pakhunchan.com',
  appSubdomain: 'openemr',             // → openemr.pakhunchan.com
  hostedZoneId: 'Z0255377ZXTWG9Y34QQT',
  instanceType: 't3.medium',
  volumeSize: 30,                       // GB, gp3
  githubRepo: 'pakhunchan/OpenEMR',
  samplePatientCount: 100,              // Synthea patients to import (0 to skip)
};

export const CONFIG_V2 = {
  projectName: 'openemr-v2',
  domainName: 'pakhunchan.com',
  appSubdomain: 'openemr-v2',          // → openemr-v2.pakhunchan.com
  hostedZoneId: 'Z0255377ZXTWG9Y34QQT',
  instanceType: 't3.medium',
  volumeSize: 30,
  githubRepo: 'pakhunchan/OpenEMR',
  samplePatientCount: 100,
};
