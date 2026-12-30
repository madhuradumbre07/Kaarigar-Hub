import { useEffect, useRef, useState } from "react";

let googleScriptPromise;

function loadGoogleIdentityServices() {
  if (window.google?.accounts?.id) return Promise.resolve();
  if (googleScriptPromise) return googleScriptPromise;

  googleScriptPromise = new Promise((resolve, reject) => {
    const script = document.createElement("script");
    script.src = "https://accounts.google.com/gsi/client";
    script.async = true;
    script.defer = true;
    script.onload = resolve;
    script.onerror = () => {
      googleScriptPromise = null;
      reject(new Error("Google sign-in could not be loaded. Please try again."));
    };
    document.head.appendChild(script);
  });

  return googleScriptPromise;
}

function GoogleAuthButton({ onCredential, onError }) {
  const containerRef = useRef(null);
  const onCredentialRef = useRef(onCredential);
  const onErrorRef = useRef(onError);
  const [loadError, setLoadError] = useState("");
  const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID;

  useEffect(() => {
    onCredentialRef.current = onCredential;
    onErrorRef.current = onError;
  }, [onCredential, onError]);

  useEffect(() => {
    if (!clientId) {
      setLoadError("Google sign-in needs VITE_GOOGLE_CLIENT_ID configured.");
      return undefined;
    }

    let active = true;
    loadGoogleIdentityServices()
      .then(() => {
        if (!active || !containerRef.current) return;
        window.google.accounts.id.initialize({
          client_id: clientId,
          callback: (response) => {
            if (!response.credential) {
              onErrorRef.current?.("Google did not return an ID token. Please try again.");
              return;
            }
            onCredentialRef.current(response.credential);
          },
        });
        const width = Math.min(
          Math.max(Math.floor(containerRef.current.clientWidth), 240),
          400,
        );
        window.google.accounts.id.renderButton(containerRef.current, {
          theme: "outline",
          size: "large",
          text: "continue_with",
          shape: "rectangular",
          width,
        });
      })
      .catch((error) => {
        if (active) setLoadError(error.message);
      });

    return () => {
      active = false;
    };
  }, [clientId]);

  return (
    <div className="google-auth">
      <div className="google-auth-control" ref={containerRef} />
      {loadError && <p className="field-error" role="status">{loadError}</p>}
    </div>
  );
}

export default GoogleAuthButton;
