import * as frontendBase from './frontend-base';
import * as frontendPlatform from './frontend-platform';

const { getStudioBaseUrl, isStudio } = frontendBase;

const mockGetBasename = jest.fn();
const mockGetSiteConfig = jest.fn();
const mockGetUrlByRouteRole = jest.fn();

// Virtual: the package is an optional peer, absent from this toolchain.
jest.mock('@openedx/frontend-base', () => ({
  getBasename: () => mockGetBasename(),
  getSiteConfig: () => mockGetSiteConfig(),
  getUrlByRouteRole: (role: string) => mockGetUrlByRouteRole(role),
}), { virtual: true });

describe('frontend-base platform adapter', () => {
  beforeEach(() => {
    mockGetBasename.mockReturnValue('/');
    mockGetUrlByRouteRole.mockReturnValue('/authoring');
  });

  afterEach(() => window.history.pushState({}, '', '/'));

  // The build swaps one adapter for the other, so nothing else would notice.
  it('exports the same names as the adapter for legacy MFEs', () => {
    expect(Object.keys(frontendBase).sort()).toEqual(Object.keys(frontendPlatform).sort());
  });

  it.each([
    ['/authoring', true],
    ['/authoring/course/course-v1:a+b+c/pages-and-resources', true],
    ['/learning/course/course-v1:a+b+c', false],
    ['/authoring-help', false],
  ])('tells whether %s is a Studio page: %s', (path, expected) => {
    window.history.pushState({}, '', path);
    expect(isStudio()).toBe(expected);
  });

  it('takes the basename of the site into account', () => {
    mockGetBasename.mockReturnValue('/apps/');
    window.history.pushState({}, '', '/apps/authoring/home');
    expect(isStudio()).toBe(true);
  });

  it.each([null, 'https://studio.example.com/authoring'])(
    'is never Studio when the site does not host Authoring (%s)',
    (url) => {
      mockGetUrlByRouteRole.mockReturnValue(url);
      window.history.pushState({}, '', '/authoring/home');
      expect(isStudio()).toBe(false);
    },
  );

  it('reads the Studio URL from the site config', () => {
    mockGetSiteConfig.mockReturnValue({ cmsBaseUrl: 'http://studio.example.com' });
    expect(getStudioBaseUrl()).toBe('http://studio.example.com');
  });
});
