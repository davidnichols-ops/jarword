/** Onboarding localStorage helpers.
 *
 * Extracted from OnboardingWizard so the heavy wizard component can be
 * lazy-loaded while these tiny helpers remain eagerly available to App.
 */

/** localStorage key recording that the user has completed onboarding. */
export const ONBOARDED_KEY = 'jarword-onboarded'

/** Returns true when the user has already completed onboarding. */
export function isOnboarded(): boolean {
  try {
    return localStorage.getItem(ONBOARDED_KEY) === 'true'
  } catch {
    return false
  }
}

/** Marks onboarding complete so the wizard won't show again. */
export function markOnboarded(): void {
  try {
    localStorage.setItem(ONBOARDED_KEY, 'true')
  } catch {
    // Ignore storage errors (private mode, quota, etc.)
  }
}

/** Clears the onboarding flag so the wizard shows again on next mount. */
export function resetOnboarding(): void {
  try {
    localStorage.removeItem(ONBOARDED_KEY)
  } catch {
    // Ignore
  }
}
