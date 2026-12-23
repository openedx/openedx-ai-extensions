// eslint-disable-next-line import/no-extraneous-dependencies
const { createConfig } = require('@openedx/frontend-build');

module.exports = createConfig('eslint', {
  settings: {
    // An optional peer that this toolchain cannot install: see types/frontend-base.d.ts.
    'import/core-modules': ['@openedx/frontend-base'],
  },
});
