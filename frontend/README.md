README

Installation:

At the frontend-app-<application> you need to add


```js
const path = require('path');

module.exports = {
  localModules: [
    {
      moduleName: '@openedx/openedx-aiext-ui',
      dir: path.resolve(__dirname, '../openedx-ai-extensions/frontend'),
      dist: 'src',
    },
  ],
};
```

Then add a plugin slot such as:

```js
    'org.openedx.frontend.learning.unit_title.v1': {
      keepDefault: true,
      plugins: [
        {
          op: PLUGIN_OPERATIONS.Insert,
          widget: {
            id: 'ai-red-line',
            type: DIRECT_PLUGIN,
            priority: 10,
            RenderWidget: RedLine,
          },
        },
      ],
```

## frontend-base sites

The package has a second entry point for sites built on
[frontend-base](https://github.com/openedx/frontend-base). Add its app to the
site config:

```ts
import { aiExtensionsApp } from '@openedx/openedx-ai-extensions-ui/frontend-base';

const siteConfig: SiteConfig = {
  // ...
  apps: [shellApp, headerApp, footerApp, learningApp, authoringApp, aiExtensionsApp],
};
```

Listed after Authoring, its page comes last on Studio's unit sidebar. The order
does not matter otherwise.

Each entry point has its own component registry. A plugin that registers
components or settings tabs must import from the same one as its host.

Both entry points share one source tree. Shared code imports the host platform
only through `src/platform`, and a name added to one adapter there must be added
to the other. Files that ship in one build only (`AIUnitSidebarPanel.tsx` and
`frontend-base/`) may import their own platform directly; the `Makefile` leaves
them out of the other build.
