import {
  createUserWithEmailAndPassword,
  onIdTokenChanged,
  reload,
  sendPasswordResetEmail,
  sendEmailVerification,
  signInWithEmailAndPassword,
  signOut,
  type Unsubscribe,
  type User,
} from "firebase/auth";

import { getFirebaseAuth, isFirebaseClientConfigured } from "@/lib/firebase/client";

export type FirebaseUserSnapshot = {
  email: string | null;
  emailVerified: boolean;
};

function snapshot(user: User): FirebaseUserSnapshot {
  return {
    email: user.email,
    emailVerified: user.emailVerified,
  };
}

export async function signInWithFirebaseEmailPassword(
  email: string,
  password: string,
): Promise<string> {
  const credential = await signInWithEmailAndPassword(
    getFirebaseAuth(),
    email,
    password,
  );
  return credential.user.getIdToken();
}

export async function signInFirebaseStaff(
  email: string,
  password: string,
): Promise<FirebaseUserSnapshot> {
  const credential = await signInWithEmailAndPassword(
    getFirebaseAuth(),
    email,
    password,
  );
  return snapshot(credential.user);
}

export async function signInFirebaseInvitee(
  email: string,
  password: string,
): Promise<FirebaseUserSnapshot> {
  const credential = await signInWithEmailAndPassword(
    getFirebaseAuth(),
    email,
    password,
  );
  return snapshot(credential.user);
}

export async function createFirebaseInvitee(
  email: string,
  password: string,
): Promise<FirebaseUserSnapshot> {
  const credential = await createUserWithEmailAndPassword(
    getFirebaseAuth(),
    email,
    password,
  );
  await sendEmailVerification(credential.user);
  return snapshot(credential.user);
}

export async function createFirebaseOwner(
  email: string,
  password: string,
): Promise<FirebaseUserSnapshot> {
  const credential = await createUserWithEmailAndPassword(
    getFirebaseAuth(),
    email,
    password,
  );
  await sendEmailVerification(credential.user);
  return snapshot(credential.user);
}

export async function resendFirebaseVerification(): Promise<void> {
  const user = getFirebaseAuth().currentUser;
  if (!user) throw new Error("No Firebase user is signed in.");
  await sendEmailVerification(user);
}

export async function sendStaffPasswordResetEmail(email: string): Promise<void> {
  await sendPasswordResetEmail(getFirebaseAuth(), email);
}

export async function refreshFirebaseInvitee(): Promise<FirebaseUserSnapshot | null> {
  const user = getFirebaseAuth().currentUser;
  if (!user) return null;
  await reload(user);
  return snapshot(user);
}

export async function refreshFirebaseStaff(): Promise<FirebaseUserSnapshot | null> {
  const user = getFirebaseAuth().currentUser;
  if (!user) return null;
  await reload(user);
  return snapshot(user);
}

export async function getFreshFirebaseIdToken(): Promise<string> {
  const user = getFirebaseAuth().currentUser;
  if (!user) throw new Error("No Firebase user is signed in.");
  return user.getIdToken(true);
}

export function subscribeToFirebaseIdToken(
  onToken: (token: string | null) => void | Promise<void>,
): Unsubscribe {
  if (!isFirebaseClientConfigured()) {
    return () => undefined;
  }

  return onIdTokenChanged(getFirebaseAuth(), async (user) => {
    if (!user) {
      await onToken(null);
      return;
    }
    await onToken(await user.getIdToken());
  });
}

export async function signOutFirebaseIfConfigured(): Promise<void> {
  if (!isFirebaseClientConfigured()) return;
  await signOut(getFirebaseAuth());
}
