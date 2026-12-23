/** Adapter for frontend-base sites. Must export the same names as `./frontend-platform`. */
import { getBasename, getSiteConfig, getUrlByRouteRole } from '@openedx/frontend-base';

export {
  camelCaseObject,
  defineMessages,
  getAuthenticatedHttpClient,
  logError,
  logInfo,
  snakeCaseObject,
  useIntl,
} from '@openedx/frontend-base';

const AUTHORING_ROLE = 'org.openedx.frontend.role.authoring';

export const getLmsBaseUrl = (): string => getSiteConfig().lmsBaseUrl;

export const getStudioBaseUrl = (): string => getSiteConfig().cmsBaseUrl;

/**
 * Whether the current page is one of Studio's. One site hosts both the learner
 * and the Studio apps, so this depends on the page, not on the build.
 *
 * It compares paths rather than reading the active route roles because those
 * are updated in an effect: a widget's first render after a navigation from
 * Learning to Studio would still see the previous page's roles.
 */
export const isStudio = (): boolean => {
  const authoringPath = getUrlByRouteRole(AUTHORING_ROLE);
  // An absolute URL means Authoring is hosted elsewhere, not on this site.
  if (!authoringPath?.startsWith('/')) { return false; }

  const root = `${(getBasename() ?? '').replace(/\/+$/, '')}${authoringPath}`;
  const { pathname } = window.location;
  return pathname === root || pathname.startsWith(`${root}/`);
};
