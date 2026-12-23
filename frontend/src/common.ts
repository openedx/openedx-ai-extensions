/**
 * The public API shared by both entry points: everything exported here is
 * published. Shared helpers that are not public belong elsewhere.
 */
import RedLine from './plugin';
import GetAIAssistanceButton from './GetAIAssistanceButton';
import ConfigurableAIAssistance, {
  registerComponent,
  registerComponents,
} from './ConfigurableAIAssistance';
import { AIExtensionsCard, AIExtensionsSettingsModal } from './ai-extensions-settings';
import { REGISTRY_NAMES, getEntries } from './extensionRegistry';
import type { RegistryEntry } from './extensionRegistry';
import {
  LibraryProblemCreator,
  LibraryProblemCreatorResponse,
} from './library-problem-creator';
import FlashcardCreator from './flashcard-study/components/FlashcardCreator';
import FlashcardStudyResponse from './flashcard-study/components/FlashcardStudyResponse';

export * as services from './services';

/*
 * - ConfigurableAIAssistance: Fetches runtime config from API and renders appropriate component
 * - GetAIAssistanceButton: Direct component for advanced users who want manual control
 * - registerComponent: Function to register a single workflow component from external plugins
 * - registerComponents: Function to register components or settings tabs
 *     registerComponents({ MyComponent })                              → workflow component
 *     registerComponents(REGISTRY_NAMES.SETTINGS, { id, label, component }) → settings tab
 * - REGISTRY_NAMES: Known registry name constants
 * - getEntries: Read all entries from a named registry
 * - AIExtensionsSettingsModal: Modal with tabbed settings for AI extensions (dynamic tabs)
 * - AIExtensionsCard: Card component for the Pages & Resources section (plugin slot)
 * - LibraryProblemCreator, LibraryProblemCreatorResponse: Create library problems in Studio
 * - FlashcardCreator, FlashcardStudyResponse: Create and study flashcards
 * - RedLine: Minimal widget to check that a slot renders
 * - services: Build the request context and call the backend
 */
export {
  GetAIAssistanceButton,
  ConfigurableAIAssistance,
  RedLine,
  LibraryProblemCreator,
  LibraryProblemCreatorResponse,
  registerComponent,
  registerComponents,
  REGISTRY_NAMES,
  getEntries,
  AIExtensionsSettingsModal,
  AIExtensionsCard,
  FlashcardCreator,
  FlashcardStudyResponse,
};
export type { RegistryEntry };
