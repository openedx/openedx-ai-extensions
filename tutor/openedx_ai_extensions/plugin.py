import os
from glob import glob
from pathlib import Path

import importlib_resources
from tutor import hooks
from tutor.__about__ import __version__ as TUTOR_VERSION
from tutormfe import hooks as tutormfe_hooks
from tutormfe.hooks import PLUGIN_SLOTS


########################
# Plugin path management
########################

PLUGIN_DIR = Path(__file__).parent

# Locate backend and frontend directories
# They should be siblings to the openedx_ai_extensions package
PACKAGE_ROOT = PLUGIN_DIR.parent
FRONTEND_CANDIDATES = [
    PACKAGE_ROOT / "openedx-ai-extensions-frontend",
    PACKAGE_ROOT.parent / "frontend",
]
FRONTEND_PATH = next((p for p in FRONTEND_CANDIDATES if p.exists()), None)
BACKEND_CANDIDATES = [
    PACKAGE_ROOT / "openedx-ai-extensions-backend",
    PACKAGE_ROOT.parent / "backend",
]
BACKEND_PATH = next((p for p in BACKEND_CANDIDATES if p.exists()), None)

# Makes the UI Slots code available for local install during the build process
hooks.Filters.DOCKER_BUILD_COMMAND.add_items([
    "--build-context", f"ai-extensions-frontend={str(FRONTEND_PATH)}",
    "--build-context", f"ai-extensions-backend={str(BACKEND_PATH)}",
])

@hooks.Filters.IMAGES_BUILD_MOUNTS.add()
def _mount_plugin(mounts, path):
    """Mount the sample plugin source code for development."""
    mounts += [("openedx-ai-extensions-backend", "/openedx/openedx-ai-extensions/backend")]
    return mounts

########################
# Configuration defaults
########################

def _tutor_major_version() -> int:
    """Major version of the running Tutor, which tracks the Open edX release."""
    try:
        return int(TUTOR_VERSION.split(".")[0])
    except (AttributeError, IndexError, ValueError):
        return 0


# Studio grew a paged unit sidebar (UnitSidebarPagesContext) in Verawood. On
# earlier releases that module does not exist, so the import that reaches it must
# not be emitted at all. Operators running a fork that lacks it can override this.
# The setting only affects the legacy Authoring MFE: in a frontend-base site, the
# app always adds its page.
UNIT_SIDEBAR_PAGES_RELEASE = 22

hooks.Filters.CONFIG_DEFAULTS.add_items([
    ("AI_EXTENSIONS_ENABLE_LLM_CACHE", False),
    ("AI_EXTENSIONS_LLM_CACHE", {}),
    ("AI_EXTENSIONS_ENABLE_EVENT_BUS_CONSUMER", False),
    (
        "AI_EXTENSIONS_ENABLE_UNIT_SIDEBAR_PAGE",
        _tutor_major_version() >= UNIT_SIDEBAR_PAGES_RELEASE,
    ),
])

# Actually connects the patch files as tutor env patches
for path in glob(str(importlib_resources.files("openedx_ai_extensions") / "patches" / "*")):
    with open(path, encoding="utf-8") as patch_file:
        hooks.Filters.ENV_PATCHES.add_item((os.path.basename(path), patch_file.read()))


########################
# Template rendering
# Required for superset-extra-assets (datasets, charts, dashboards)
########################

hooks.Filters.ENV_TEMPLATE_ROOTS.add_items(
    [
        str(importlib_resources.files("openedx_ai_extensions") / "templates"),
    ]
)

hooks.Filters.ENV_TEMPLATE_TARGETS.add_items(
    [
        ("openedx-ai-extensions/build", "plugins"),
        ("openedx-ai-extensions/build/assets", "plugins"),
    ],
)


########################
# Frontend-base site (Willow and above)
########################

# tutor-mfe has no FRONTEND_APPS before Verawood.
FRONTEND_APPS = getattr(tutormfe_hooks, "FRONTEND_APPS", None)

if FRONTEND_APPS is not None:

    # Low priority: other plugins may still enable or disable the host apps.
    @FRONTEND_APPS.add(priority=hooks.priorities.LOW)
    def _add_ai_extensions_frontend_app(apps):
        """
        Add the AI widgets to the frontend-base site, if it hosts one of the apps
        whose slots they fill. Verawood has a site too, but its Learning and
        Authoring are legacy MFEs, which PLUGIN_SLOTS below takes care of.
        """
        apps_with_our_slots = ("learning", "authoring")
        if any(apps.get(app, {}).get("enabled") for app in apps_with_our_slots):
            apps.setdefault("ai-extensions", {
                "npm_package": "@openedx/openedx-ai-extensions-ui",
                # Not on npm: the mfe-dockerfile-pre-npm-install-site patch
                # builds it. A tarball, because npm links to a plain directory,
                # and then resolves React from that directory instead of the site.
                # The image stage behind `tutor mfe update-site-lockfile` never
                # builds the tarball, so disable this plugin to run that command.
                "npm_version": "file:/openedx/ai-extensions-ui.tgz",
                "enabled": True,
            })
        return apps


########################
# UI Slot configurations (legacy MFEs)
########################

PLUGIN_SLOTS.add_items(
    [
        (
            "learning",
            "org.openedx.frontend.learning.unit_title.v1",
            """
          {
            op: PLUGIN_OPERATIONS.Insert,
            widget: {
                id: 'ai-assist-button',
                priority: 10,
                type: DIRECT_PLUGIN,
                RenderWidget: ConfigurableAIAssistance,
            },
          }""",
        ),
        # The paged sidebar. Wrapping rather than inserting: on Verawood the
        # default contents are the sidebar itself, and an inserted widget lands
        # beside it instead of in it. AIUnitSidebarPanel re-provides the pages
        # context with one extra page, so the box joins the icon rail.
        (
            "authoring",
            "org.openedx.frontend.authoring.course_unit_sidebar.v2",
            """
          {
            op: PLUGIN_OPERATIONS.Wrap,
            widgetId: 'default_contents',
            wrapper: ({ component, pluginProps }) => (
              <AIUnitSidebarPanel
                PagesContext={AIUnitSidebarPagesContext}
                {...pluginProps}
              >
                {component}
              </AIUnitSidebarPanel>
            ),
          }""",
        ),
        # The legacy sidebar, which the v2 wrapper deliberately leaves alone:
        # Verawood falls back to it whenever ENABLE_UNIT_PAGE_NEW_DESIGN is off,
        # and Ulmo and Teak have no paged sidebar at all. The v1 slot sits inside
        # the sidebar's own padded, width-capped column, so the box lines up with
        # the publish and location sections instead of hanging below them.
        (
            "authoring",
            "org.openedx.frontend.authoring.course_unit_sidebar.v1",
            """
          {
            op: PLUGIN_OPERATIONS.Insert,
            widget: {
                id: 'ai-assist-button-course-outline-sidebar',
                priority: 60,
                type: DIRECT_PLUGIN,
                RenderWidget: ConfigurableAIAssistance,
            },
          }""",
        ),
        (
            "authoring",
            "org.openedx.frontend.authoring.additional_course_plugin.v1",
            """
            {
                op: PLUGIN_OPERATIONS.Insert,
                widget: {
                    id: 'ai-extensions-settings-card',
                    type: DIRECT_PLUGIN,
                    RenderWidget: AIExtensionsCard
                },
            }"""
        )
    ]
)
