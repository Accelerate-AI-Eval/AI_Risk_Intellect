const SESSION_KEY = "airisk_session";

export function isAuthenticated(): boolean {
  return sessionStorage.getItem(SESSION_KEY) === "1";
}

export function setSession(): void {
  sessionStorage.setItem(SESSION_KEY, "1");
}

export function clearSession(): void {
  sessionStorage.removeItem(SESSION_KEY);
}
