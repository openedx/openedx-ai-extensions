/**
 * The host platform: the only module the shared code imports it through.
 *
 * This file selects the adapter for legacy MFEs. The build for frontend-base
 * sites replaces it with `./frontend-base` (see the Makefile), so the two
 * adapters must export the same names. Dropping legacy support means deleting
 * `./frontend-platform` and pointing this file at the other one.
 */
export * from './frontend-platform';
