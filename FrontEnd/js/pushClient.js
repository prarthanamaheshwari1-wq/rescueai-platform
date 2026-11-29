const RESCUEAI_API_BASE =
  window.RESCUEAI_API_BASE ||
  (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1"
    ? "http://localhost:5000"
    : window.location.origin);

function urlBase64ToUint8Array(base64String) {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = window.atob(base64);
  const outputArray = new Uint8Array(rawData.length);
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

async function registerAndSubscribePush(authToken) {
  if (!authToken) return null;

  if (!("serviceWorker" in navigator) || !("PushManager" in window) || !("Notification" in window)) {
    console.warn("[PushClient] Browser does not support Web Push notifications.");
    return null;
  }

  let permission = Notification.permission;
  if (permission === "default") {
    permission = await Notification.requestPermission();
  }

  if (permission !== "granted") {
    console.warn("[PushClient] Notification permission not granted:", permission);
    return null;
  }

  const registration = await navigator.serviceWorker.register("sw.js");
  await navigator.serviceWorker.ready;

  const keyRes = await fetch(`${RESCUEAI_API_BASE}/api/notifications/vapid-public-key`);
  if (!keyRes.ok) {
    throw new Error("Failed to fetch VAPID public key");
  }
  const { publicKey } = await keyRes.json();

  let subscription = await registration.pushManager.getSubscription();
  if (!subscription) {
    subscription = await registration.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(publicKey)
    });
  }

  const subRes = await fetch(`${RESCUEAI_API_BASE}/api/notifications/subscribe`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${authToken}`
    },
    body: JSON.stringify({ subscription })
  });

  if (!subRes.ok) {
    throw new Error("Failed to save push subscription on server");
  }

  return subscription;
}

window.registerAndSubscribePush = registerAndSubscribePush;