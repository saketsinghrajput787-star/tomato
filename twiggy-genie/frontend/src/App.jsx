import { useEffect, useRef, useState } from "react";
import { isSupabaseConfigured, supabase } from "./lib/supabase";
import "./App.css";

const DEFAULT_API_BASE =
  typeof window !== "undefined" &&
  (window.location.hostname === "localhost" || window.location.hostname === "127.0.0.1")
    ? "http://127.0.0.1:8000"
    : "https://tomato-hers.onrender.com";

const API_BASE = (import.meta.env.VITE_API_BASE || DEFAULT_API_BASE).replace(/\/+$/, "");
const CHAT_TIMEOUT_MS = 35000;

const CITIES = ["Bengaluru", "Mumbai", "Delhi", "Hyderabad", "Chennai", "Pune"];
const BIRYANI_CITIES = new Set(["Hyderabad", "Mumbai", "Chennai"]);

const DIETS = [
  { value: "veg", label: "Vegetarian" },
  { value: "jain", label: "Jain" },
  { value: "eggetarian", label: "Eggetarian" },
  { value: "nonveg", label: "Non-Veg" },
];

function getQuickPrompts(city) {
  if (BIRYANI_CITIES.has(city)) {
    return [
      { emoji: "🍛", title: "Spicy biryani under ₹400", sub: `Available in ${city}`, text: "Find spicy biryani under 400" },
      { emoji: "🌿", title: "Veg Dum Biryani", sub: "Filter by your diet & allergens", text: "Show me Veg Dum Biryani under 350" },
      { emoji: "🧀", title: "Paneer Biryani", sub: "High-rated safe picks", text: "Find Paneer Biryani under 350" },
      { emoji: "🌶️", title: "Spicy picks under ₹300", sub: "Budget-friendly meals", text: "Show me something spicy under 300" },
    ];
  }
  return [
    { emoji: "🌶️", title: "Spicy veg under ₹300", sub: "Top-rated picks in " + city, text: "Show me spicy veg dishes under 300" },
    { emoji: "🍚", title: "Schezwan Fried Rice", sub: "Fast & spicy vegetarian dish", text: "Find Schezwan Fried Rice under 300" },
    { emoji: "🥘", title: "Kadai Paneer or Chole Bhature", sub: "Hearty North Indian options", text: "Show me Kadai Paneer under 350" },
    { emoji: "🥟", title: "Pav Bhaji & street food", sub: "Quick spicy bites under ₹250", text: "Find spicy Pav Bhaji under 250" },
  ];
}

function formatTime(date = new Date()) {
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function getToolCategory(toolName = "") {
  if (["add_to_cart", "update_cart_item", "clear_cart"].includes(toolName)) return "write";
  if (["preview_order", "place_order", "get_order_status"].includes(toolName)) return "order";
  return "read";
}

function formatJson(value) {
  if (value === null || value === undefined) return "";
  if (typeof value === "string") {
    try {
      return JSON.stringify(JSON.parse(value), null, 2);
    } catch {
      return value;
    }
  }
  return JSON.stringify(value, null, 2);
}

async function extractError(res) {
  const raw = await res.text();
  if (!raw) return `HTTP ${res.status} ${res.statusText || "Request failed"}`;
  try {
    const parsed = JSON.parse(raw);
    if (typeof parsed?.detail === "string") return parsed.detail;
    if (parsed?.detail) return JSON.stringify(parsed.detail);
    if (typeof parsed?.error === "string") return parsed.error;
    return raw.slice(0, 360);
  } catch {
    return raw.slice(0, 360);
  }
}

function FlameIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 2c1.8 2.8 4 4.2 4 7.5a4 4 0 1 1-8 0c0-1.6.7-2.9 1.6-4.1" />
      <path d="M5 14.5h14l-1.3 4.3A2 2 0 0 1 15.8 20H8.2a2 2 0 0 1-1.9-1.2L5 14.5Z" />
      <path d="M3 14.5h18" />
    </svg>
  );
}

function SparkleIcon({ size = 15 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3Z" />
    </svg>
  );
}

function SendIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M22 2L11 13" />
      <path d="M22 2l-7 20-4-9-9-4 20-7Z" />
    </svg>
  );
}

function CartIcon() {
  return (
    <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="9" cy="20" r="1.5" />
      <circle cx="18" cy="20" r="1.5" />
      <path d="M2 3h3l2.4 11.2a2 2 0 0 0 2 1.6h8.7a2 2 0 0 0 2-1.6L22 7H6" />
    </svg>
  );
}

function ChevronIcon({ open }) {
  return (
    <svg className={`chevron ${open ? "open" : ""}`} width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="m6 9 6 6 6-6" />
    </svg>
  );
}

function GenieLampIcon() {
  return (
    <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M5 14h11l4-4c.8-.8 1.5-.2 1.2.8-.6 2-2.2 4.2-4.2 5.2H6.5C4.5 16 3 14.5 3 13c0-1.2 1-2 2-2" />
      <path d="M8 10c0-2.2 1.8-4 4-4 1.5 0 2.8.8 3.5 2" />
      <path d="M12 3v1" />
      <path d="M7 19h10" />
      <path d="M9 16l-1 3" />
      <path d="M15 16l1 3" />
    </svg>
  );
}

function ClockIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <circle cx="12" cy="12" r="9" />
      <path d="M12 7v5l3 2" />
    </svg>
  );
}

function WalletIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M3 7a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7Z" />
      <path d="M16 12h5" />
    </svg>
  );
}

function PinIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M12 21s-6-5.3-6-10a6 6 0 1 1 12 0c0 4.7-6 10-6 10Z" />
      <circle cx="12" cy="11" r="2.2" />
    </svg>
  );
}

function GoogleIcon() {
  return (
    <svg width="15" height="15" viewBox="0 0 24 24" aria-hidden="true">
      <path
        fill="#4285F4"
        d="M23.745 12.27c0-.7-.06-1.4-.19-2.07H12v4.51h6.6c-.29 1.52-1.14 2.82-2.4 3.68v3.05h3.88c2.27-2.09 3.665-5.17 3.665-9.17Z"
      />
      <path
        fill="#34A853"
        d="M12 24c3.24 0 5.95-1.08 7.93-2.91l-3.88-3.05c-1.08.72-2.45 1.16-4.05 1.16-3.12 0-5.77-2.11-6.72-4.96H1.29v3.14C3.26 21.3 7.31 24 12 24Z"
      />
      <path
        fill="#FBBC05"
        d="M5.28 14.24c-.24-.72-.38-1.49-.38-2.24s.14-1.52.38-2.24V6.62H1.29C.47 8.24 0 10.06 0 12s.47 3.76 1.29 5.38l3.99-3.14Z"
      />
      <path
        fill="#EA4335"
        d="M12 4.75c1.77 0 3.35.61 4.6 1.8l3.42-3.42C17.95 1.19 15.24 0 12 0 7.31 0 3.26 2.7 1.29 6.62l3.99 3.14c.95-2.85 3.6-4.96 6.72-4.96Z"
      />
    </svg>
  );
}

function MicIcon() {
  return (
    <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <rect x="9" y="2" width="6" height="12" rx="3" />
      <path d="M5 10a7 7 0 0 0 14 0" />
      <path d="M12 19v3" />
      <path d="M8 22h8" />
    </svg>
  );
}

function SpeakerIcon({ muted }) {
  return muted ? (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M11 5L6 9H2v6h4l5 4V5Z" />
      <path d="m22 9-6 6" />
      <path d="m16 9 6 6" />
    </svg>
  ) : (
    <svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M11 5L6 9H2v6h4l5 4V5Z" />
      <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
      <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
    </svg>
  );
}

function cleanTextForSpeech(text = "") {
  return text
    .replace(/```[\s\S]*?```/g, " ")
    .replace(/\[([^\]]+)\]\([^)]+\)/g, "$1")
    .replace(/^\s*[-•]\s+/gm, "")
    .replace(/[*_~`#>|]+/g, " ")
    .replace(/\p{Extended_Pictographic}/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function pickIndianOrEnglishVoice(voices) {
  if (!Array.isArray(voices) || voices.length === 0) return null;
  return (
    voices.find((v) => v.lang?.toLowerCase() === "en-in") ||
    voices.find((v) => v.lang?.toLowerCase().startsWith("en-in")) ||
    voices.find((v) => v.lang?.toLowerCase().startsWith("en") && v.default) ||
    voices.find((v) => v.lang?.toLowerCase().startsWith("en")) ||
    null
  );
}

function DishCard({ dish, onAdd, adding, added }) {
  const spice = Math.max(0, Math.min(5, Number(dish.spice_level) || 0));
  const vegClass = dish.veg_type === "nonveg" ? "nonveg" : dish.veg_type === "egg" ? "egg" : "veg";

  return (
    <article className="dish-card">
      <div>
        <div className="dish-head">
          <div className="dish-title-wrap">
            <span className={`diet-mark ${vegClass}`} title={dish.veg_type || "veg"} />
            <div>
              <h3 className="dish-name">{dish.name}</h3>
              {dish.restaurant_name && <div className="dish-rest">{dish.restaurant_name}</div>}
            </div>
          </div>
          {dish.rating != null && <span className="rating-pill">★ {Number(dish.rating).toFixed(1)}</span>}
        </div>

        <div className="dish-meta-row" style={{ marginTop: 10 }}>
          <span className="spice-meter" title={`Spice level ${spice}/5`} aria-label={`Spice level ${spice} of 5`}>
            {[1, 2, 3, 4, 5].map((lvl) => (
              <span key={lvl} className={`spice-pip ${lvl <= spice ? "lit" : ""}`}>
                🌶
              </span>
            ))}
          </span>
          {dish.eta_minutes != null && <span className="eta-tag">{dish.eta_minutes} min</span>}
        </div>
      </div>

      <div className="dish-footer">
        <span className="dish-price">₹{Number(dish.price).toFixed(0)}</span>
        <button
          type="button"
          className={`btn-add-dish ${added ? "added" : ""}`}
          disabled={adding}
          onClick={() => onAdd(dish.id)}
        >
          {adding ? (
            <>
              <span className="spinner" />
              Adding
            </>
          ) : added ? (
            "✓ Added"
          ) : (
            "+ Add to Cart"
          )}
        </button>
      </div>
    </article>
  );
}

export default function App() {
  const [token, setToken] = useState("");
  const [authUser, setAuthUser] = useState(null);
  const [authLoading, setAuthLoading] = useState(true);
  const [sessionState, setSessionState] = useState("loading");
  const [sessionError, setSessionError] = useState("");
  const [profile, setProfile] = useState({
    city: "Bengaluru",
    diet: "veg",
    allergens: "peanut",
    budget: 400,
  });

  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  const [toolTrace, setToolTrace] = useState([]);
  const [traceOpen, setTraceOpen] = useState(false);

  const [cart, setCart] = useState({ items: [], total_amount: 0, wallet_balance: 2000 });
  const [walletBalance, setWalletBalance] = useState(2000);
  const [cartBusy, setCartBusy] = useState(false);
  const [cartError, setCartError] = useState("");
  const [addingDishId, setAddingDishId] = useState("");
  const [addedIds, setAddedIds] = useState({});

  const [orderPreview, setOrderPreview] = useState(null);
  const [usedConfirmationIds, setUsedConfirmationIds] = useState({});
  const [highValueAck, setHighValueAck] = useState(false);
  const [placedOrder, setPlacedOrder] = useState(null);
  const [orderBusy, setOrderBusy] = useState(false);

  const [listening, setListening] = useState(false);
  const [voiceReply, setVoiceReply] = useState(false);
  const [speaking, setSpeaking] = useState(false);
  const [modalListening, setModalListening] = useState(false);
  const [modalVoiceFeedback, setModalVoiceFeedback] = useState("");

  const feedEndRef = useRef(null);
  const abortRef = useRef(null);
  const recognitionRef = useRef(null);
  const modalRecRef = useRef(null);

  const speechRecCtor =
    typeof window !== "undefined"
      ? window.SpeechRecognition || window.webkitSpeechRecognition
      : null;
  const speechRecSupported = Boolean(speechRecCtor);
  const speechSynthSupported = typeof window !== "undefined" && "speechSynthesis" in window;

  function stopSpeaking() {
    if (speechSynthSupported) {
      window.speechSynthesis.cancel();
    }
    setSpeaking(false);
  }

  function speakReply(text) {
    if (!voiceReply || !speechSynthSupported) return;
    const cleaned = cleanTextForSpeech(text);
    if (!cleaned) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(cleaned);
    utterance.lang = "en-IN";
    const selectedVoice = pickIndianOrEnglishVoice(window.speechSynthesis.getVoices());
    if (selectedVoice) utterance.voice = selectedVoice;
    utterance.rate = 1.02;
    utterance.onstart = () => setSpeaking(true);
    utterance.onend = () => setSpeaking(false);
    utterance.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utterance);
  }

  useEffect(() => {
    feedEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  // Poll GET /api/orders/{order_id} every 5s until status reaches "delivered"
  useEffect(() => {
    const orderId = placedOrder?.id;
    const status = placedOrder?.status;
    if (!orderId || !token || status === "delivered") return;

    const intervalId = setInterval(async () => {
      try {
        const res = await fetch(`${API_BASE}/api/orders/${encodeURIComponent(orderId)}`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        if (!res.ok) return;
        const updated = await res.json();
        if (updated?.id && updated?.status) {
          setPlacedOrder(updated);
        }
      } catch {
        // Ignore transient polling errors
      }
    }, 5000);

    return () => clearInterval(intervalId);
  }, [placedOrder?.id, placedOrder?.status, token]);

  function closeOrderModal() {
    modalRecRef.current?.abort();
    setModalListening(false);
    setModalVoiceFeedback("");
    setOrderPreview(null);
  }

  // Close Order Preview Modal on Escape & cleanup modal voice recognition
  useEffect(() => {
    if (!orderPreview) {
      modalRecRef.current?.abort();
      return;
    }
    const onKeyDown = (e) => {
      if (e.key === "Escape" && !orderBusy) {
        closeOrderModal();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      modalRecRef.current?.abort();
    };
  }, [orderPreview, orderBusy]);

  async function initSession(customProfile = profile, pendingPrompt = null, forceGuest = false) {
    abortRef.current?.abort();
    setSessionError("");
    setCartError("");
    setOrderPreview(null);
    setPlacedOrder(null);

    if (!forceGuest && authUser && token) {
      setMessages([]);
      setUsedConfirmationIds({});
      setToolTrace([]);
      setAddedIds({});
      setSessionState("ready");
      if (pendingPrompt) {
        setTimeout(() => sendChatText(pendingPrompt, token, []), 50);
      }
      return;
    }

    setSessionState("loading");

    try {
      const res = await fetch(`${API_BASE}/api/eval/token`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          diet: customProfile.diet,
          allergens: customProfile.allergens
            .split(",")
            .map((a) => a.trim())
            .filter(Boolean),
          city: customProfile.city,
          budget: Number(customProfile.budget) || 400,
        }),
      });
      if (!res.ok) {
        const detail = await extractError(res);
        throw new Error(`HTTP ${res.status}: ${detail}`);
      }
      const data = await res.json();
      if (!data?.token) throw new Error("Server did not return a session token.");

      setToken(data.token);
      setMessages([]);
      setCart({ items: [], total_amount: 0, wallet_balance: 2000 });
      setWalletBalance(2000);
      setUsedConfirmationIds({});
      setToolTrace([]);
      setAddedIds({});
      setSessionState("ready");

      if (pendingPrompt) {
        setTimeout(() => sendChatText(pendingPrompt, data.token, []), 50);
      }
    } catch (err) {
      setToken("");
      setSessionState("error");
      setSessionError(err instanceof Error ? err.message : `Could not reach ${API_BASE}.`);
    }
  }

  async function loadUserCart(accessToken) {
    try {
      const res = await fetch(`${API_BASE}/api/cart`, {
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      if (!res.ok) return;
      const cartData = await res.json();
      if (cartData) {
        setCart(cartData);
        if (typeof cartData.wallet_balance === "number") {
          setWalletBalance(cartData.wallet_balance);
        }
      }
    } catch {
      // Ignore transient cart sync error on initial sign-in
    }
  }

  useEffect(() => {
    let cancelled = false;
    let authSub = null;

    async function bootstrapAuth() {
      try {
        if (supabase) {
          const { data } = await supabase.auth.getSession();
          const session = data?.session;
          if (session?.access_token && !cancelled) {
            const u = session.user;
            setAuthUser({
              id: u.id,
              name: u.user_metadata?.full_name || u.user_metadata?.name || u.email || "Signed-in User",
              avatarUrl: u.user_metadata?.avatar_url || "",
            });
            setToken(session.access_token);
            setSessionState("ready");
            loadUserCart(session.access_token);
          }

          const { data: listener } = supabase.auth.onAuthStateChange((_event, nextSession) => {
            if (cancelled) return;
            if (nextSession?.access_token) {
              const u = nextSession.user;
              setAuthUser({
                id: u.id,
                name: u.user_metadata?.full_name || u.user_metadata?.name || u.email || "Signed-in User",
                avatarUrl: u.user_metadata?.avatar_url || "",
              });
              setToken(nextSession.access_token);
              setSessionState("ready");
              setSessionError("");
              setAuthLoading(false);
              loadUserCart(nextSession.access_token);
            } else {
              setAuthUser(null);
              setToken("");
              setMessages([]);
              setCart({ items: [], total_amount: 0, wallet_balance: 2000 });
              setWalletBalance(2000);
              setPlacedOrder(null);
              setOrderPreview(null);
              setToolTrace([]);
              setUsedConfirmationIds({});
              setAuthLoading(false);
            }
          });
          authSub = listener?.subscription || null;
        }
      } catch (err) {
        if (!cancelled) {
          setSessionError(err instanceof Error ? err.message : "Failed to check authentication session.");
        }
      } finally {
        if (!cancelled) {
          setAuthLoading(false);
        }
      }
    }

    bootstrapAuth();
    return () => {
      cancelled = true;
      authSub?.unsubscribe();
      abortRef.current?.abort();
      recognitionRef.current?.abort();
      modalRecRef.current?.abort();
      if (typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
      }
    };
  }, []);

  async function handleGoogleSignIn() {
    if (!supabase) {
      setSessionError(
        "Google Auth requires VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY in frontend env."
      );
      return;
    }
    setSessionError("");
    const { error } = await supabase.auth.signInWithOAuth({
      provider: "google",
      options: { redirectTo: window.location.origin },
    });
    if (error) {
      setSessionError(error.message);
    }
  }

  async function handleSignOut() {
    stopSpeaking();
    abortRef.current?.abort();
    if (supabase) {
      await supabase.auth.signOut();
    }
    setAuthUser(null);
    setToken("");
    setMessages([]);
    setCart({ items: [], total_amount: 0, wallet_balance: 2000 });
    setWalletBalance(2000);
    setPlacedOrder(null);
    setOrderPreview(null);
    setToolTrace([]);
    setUsedConfirmationIds({});
  }

  async function sendChatText(rawText, overrideToken = token, baseMessages = messages) {
    const text = rawText.trim();
    if (!text || !overrideToken || loading) return;

    stopSpeaking();
    const userMsg = { role: "user", content: text, timestamp: formatTime() };
    const nextMessages = [...baseMessages, userMsg];
    setMessages(nextMessages);
    setInput("");
    setLoading(true);
    setCartError("");
    setOrderPreview(null);

    const controller = new AbortController();
    abortRef.current = controller;
    const timeoutId = setTimeout(() => controller.abort(), CHAT_TIMEOUT_MS);

    try {
      const apiMessages = nextMessages
        .filter((m) => !m.isError)
        .map((m) => {
          if (m.role !== "assistant") {
            return { role: m.role, content: m.content };
          }
          const extras = [];
          if (Array.isArray(m.dishes) && m.dishes.length > 0) {
            const dishHints = m.dishes
              .map((d) => `${d.name} [id=${d.id}, ₹${Number(d.price).toFixed(0)}]`)
              .join("; ");
            extras.push(`(Shown dishes: ${dishHints})`);
          }
          if (m.orderPreview?.confirmation_id) {
            extras.push(
              `(Order preview: confirmation_id=${m.orderPreview.confirmation_id}, total=₹${Number(m.orderPreview.total_amount).toFixed(2)}, voice_pay_eligible=${Boolean(m.orderPreview.voice_pay_eligible)})`
            );
          }
          return {
            role: m.role,
            content: extras.length ? `${m.content}\n${extras.join("\n")}` : m.content,
          };
        });

      const res = await fetch(`${API_BASE}/api/chat`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${overrideToken}`,
        },
        body: JSON.stringify({
          messages: apiMessages,
          filters: {
            city: profile.city,
            diet: profile.diet,
            allergens: profile.allergens
              .split(",")
              .map((a) => a.trim().toLowerCase())
              .filter(Boolean),
            budget: Number(profile.budget) || 400,
          },
        }),
        signal: controller.signal,
      });

      if (!res.ok) {
        const detail = await extractError(res);
        setMessages([
          ...nextMessages,
          {
            role: "assistant",
            isError: true,
            statusCode: res.status,
            retryPrompt: text,
            content: detail,
            timestamp: formatTime(),
          },
        ]);
        return;
      }

      const data = await res.json();
      const trace = Array.isArray(data.tool_trace) ? data.tool_trace : [];
      const dishes = Array.isArray(data.dishes) ? data.dishes : [];
      const replyText = data.reply || (dishes.length ? "Here are the best safe matches for you:" : "Done!");
      setMessages([
        ...nextMessages,
        {
          role: "assistant",
          content: replyText,
          dishes,
          matchInfo: data.match_info || null,
          orderPreview: data.order_preview || null,
          toolsUsed: trace.length,
          timestamp: formatTime(),
        },
      ]);
      speakReply(replyText);
      setToolTrace(trace);
      if (data.cart) {
        setCart(data.cart);
        if (typeof data.cart.wallet_balance === "number") setWalletBalance(data.cart.wallet_balance);
      }
      if (data.order_preview?.confirmation_id) {
        setHighValueAck(false);
        setOrderPreview(data.order_preview);
        if (typeof data.order_preview.wallet_balance === "number") {
          setWalletBalance(data.order_preview.wallet_balance);
        }
      }
      if (data.placed_order?.id) {
        setPlacedOrder(data.placed_order);
        setOrderPreview(null);
        if (data.placed_order.confirmation_id) {
          setUsedConfirmationIds((prev) => ({
            ...prev,
            [data.placed_order.confirmation_id]: true,
          }));
        }
        if (typeof data.placed_order.wallet_balance === "number") {
          setWalletBalance(data.placed_order.wallet_balance);
        }
      }
    } catch (err) {
      const isTimeout = err instanceof DOMException && err.name === "AbortError";
      setMessages([
        ...nextMessages,
        {
          role: "assistant",
          isError: true,
          statusCode: isTimeout ? "TIMEOUT" : undefined,
          retryPrompt: text,
          content: isTimeout
            ? `Genie took longer than ${CHAT_TIMEOUT_MS / 1000}s to respond. This usually happens during Groq rate limits — tap Retry.`
            : err instanceof Error
              ? `Network error contacting ${API_BASE}: ${err.message}`
              : `Could not reach backend server at ${API_BASE}.`,
          timestamp: formatTime(),
        },
      ]);
    } finally {
      clearTimeout(timeoutId);
      setLoading(false);
    }
  }

  function handleRetry(promptText, errIdx) {
    const historyWithoutLastError = messages.slice(0, Math.max(0, errIdx - 1));
    sendChatText(promptText, token, historyWithoutLastError);
  }

  function handleSwitchCity(newCity, query) {
    const nextProfile = { ...profile, city: newCity };
    setProfile(nextProfile);
    initSession(nextProfile, query ? `Find spicy ${query} under ${nextProfile.budget || 400}` : null);
  }

  async function handleAddDish(dishId) {
    if (!token || addingDishId) return;
    setAddingDishId(dishId);
    setCartError("");
    setPlacedOrder(null);
    setOrderPreview(null);

    try {
      const res = await fetch(`${API_BASE}/api/cart/items`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ dish_id: dishId, quantity: 1 }),
      });
      if (!res.ok) {
        throw new Error(`HTTP ${res.status}: ${await extractError(res)}`);
      }
      const data = await res.json();
      if (data?.error) {
        setCartError(data.error);
        return;
      }
      setCart(data);
      setAddedIds((prev) => ({ ...prev, [dishId]: true }));
      setTimeout(() => {
        setAddedIds((prev) => {
          const copy = { ...prev };
          delete copy[dishId];
          return copy;
        });
      }, 1800);
    } catch (err) {
      setCartError(err instanceof Error ? err.message : "Failed to add dish.");
    } finally {
      setAddingDishId("");
    }
  }

  async function updateCartQty(dishId, quantity) {
    if (!token || cartBusy) return;
    setCartBusy(true);
    setCartError("");
    setOrderPreview(null);
    try {
      const res = await fetch(`${API_BASE}/api/cart/items/${encodeURIComponent(dishId)}`, {
        method: "PATCH",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({ quantity }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}: ${await extractError(res)}`);
      setCart(await res.json());
    } catch (err) {
      setCartError(err instanceof Error ? err.message : "Failed to update cart.");
    } finally {
      setCartBusy(false);
    }
  }

  async function handleClearCart() {
    if (!token || cartBusy || cart.items.length === 0) return;
    setCartBusy(true);
    setCartError("");
    setOrderPreview(null);
    try {
      const res = await fetch(`${API_BASE}/api/cart`, {
        method: "DELETE",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}: ${await extractError(res)}`);
      setCart(await res.json());
    } catch (err) {
      setCartError(err instanceof Error ? err.message : "Failed to clear cart.");
    } finally {
      setCartBusy(false);
    }
  }

  async function handlePreviewOrder() {
    if (!token || orderBusy || cart.items.length === 0) return;
    setOrderBusy(true);
    setCartError("");
    setPlacedOrder(null);
    try {
      const res = await fetch(`${API_BASE}/api/orders/preview`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}: ${await extractError(res)}`);
      const data = await res.json();
      if (data?.error) {
        setCartError(data.error);
        return;
      }
      setHighValueAck(false);
      setOrderPreview(data);
      if (typeof data.wallet_balance === "number") setWalletBalance(data.wallet_balance);
    } catch (err) {
      setCartError(err instanceof Error ? err.message : "Failed to preview order.");
    } finally {
      setOrderBusy(false);
    }
  }

  async function handleConfirmOrder(paymentMethod = "manual_confirm", previewOverride = null) {
    const targetPreview = previewOverride || orderPreview;
    if (!token || orderBusy || !targetPreview?.confirmation_id) return;
    if (
      paymentMethod === "manual_confirm" &&
      targetPreview.requires_high_value_reconfirm &&
      !highValueAck &&
      !previewOverride
    ) {
      return;
    }
    setOrderBusy(true);
    setCartError("");
    try {
      const res = await fetch(`${API_BASE}/api/orders`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          Authorization: `Bearer ${token}`,
        },
        body: JSON.stringify({
          confirmation_id: targetPreview.confirmation_id,
          high_value_confirmed: Boolean(targetPreview.requires_high_value_reconfirm && highValueAck),
          payment_method: paymentMethod,
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}: ${await extractError(res)}`);
      const data = await res.json();
      if (data?.error) {
        setCartError(data.error);
        return;
      }
      const newBalance =
        typeof data.wallet_balance === "number" ? data.wallet_balance : walletBalance;
      setPlacedOrder(data);
      setOrderPreview(null);
      setUsedConfirmationIds((prev) => ({
        ...prev,
        [targetPreview.confirmation_id]: true,
      }));
      setWalletBalance(newBalance);
      setCart({ items: [], total_amount: 0, wallet_balance: newBalance });

      const confirmMsg = `Order confirmed! Your order ID is ${data.id}. Total paid: ₹${Number(data.total_amount).toFixed(0)}. Updated Twiggy Lite Wallet balance: ₹${Number(newBalance).toFixed(0)}. Enjoy your meal!`;
      setMessages((prev) => [
        ...prev,
        {
          role: "assistant",
          content: confirmMsg,
          timestamp: formatTime(),
        },
      ]);
      speakReply(confirmMsg);
    } catch (err) {
      setCartError(err instanceof Error ? err.message : "Failed to place order.");
    } finally {
      setOrderBusy(false);
    }
  }

  function toggleMic() {
    if (!speechRecCtor || sessionState !== "ready" || loading) return;

    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }

    stopSpeaking();
    const recognition = new speechRecCtor();
    recognition.lang = "en-IN";
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.maxAlternatives = 1;
    recognitionRef.current = recognition;

    let finalTranscript = "";

    recognition.onstart = () => setListening(true);
    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const piece = event.results[i][0]?.transcript || "";
        if (event.results[i].isFinal) {
          finalTranscript += piece;
        } else {
          interim += piece;
        }
      }
      const combined = (finalTranscript || interim).trim();
      if (combined) setInput(combined);
      if (finalTranscript.trim()) {
        recognition.stop();
        setListening(false);
        sendChatText(finalTranscript.trim());
      }
    };
    recognition.onerror = () => {
      setListening(false);
    };
    recognition.onend = () => {
      setListening(false);
    };

    try {
      recognition.start();
    } catch {
      setListening(false);
    }
  }

  function toggleVoiceReply() {
    if (!speechSynthSupported) return;
    setVoiceReply((prev) => {
      const next = !prev;
      if (!next) stopSpeaking();
      return next;
    });
  }

  function toggleModalMic() {
    if (!speechRecCtor || !orderPreview?.voice_pay_eligible || orderBusy) return;

    if (modalListening && modalRecRef.current) {
      modalRecRef.current.stop();
      setModalListening(false);
      return;
    }

    stopSpeaking();
    setModalVoiceFeedback("");
    const recognition = new speechRecCtor();
    recognition.lang = "en-IN";
    recognition.interimResults = true;
    recognition.continuous = false;
    recognition.maxAlternatives = 1;
    modalRecRef.current = recognition;

    let finalTranscript = "";

    recognition.onstart = () => setModalListening(true);
    recognition.onresult = (event) => {
      let interim = "";
      for (let i = event.resultIndex; i < event.results.length; i++) {
        const piece = event.results[i][0]?.transcript || "";
        if (event.results[i].isFinal) {
          finalTranscript += piece;
        } else {
          interim += piece;
        }
      }
      if (interim.trim() && !finalTranscript.trim()) {
        setModalVoiceFeedback(`Hearing: "${interim.trim()}"`);
      }
      const spoken = finalTranscript.trim();
      if (spoken) {
        recognition.stop();
        setModalListening(false);
        const low = spoken.toLowerCase();
        if (low.includes("cancel") || /\b(no|nope|stop|close)\b/.test(low)) {
          closeOrderModal();
          return;
        }
        if (/\b(pay|payment|yes|confirm|place order|proceed)\b/.test(low)) {
          setModalVoiceFeedback(`Confirmed: "${spoken}" — paying with Voice Lite…`);
          handleConfirmOrder("voice_lite");
          return;
        }
        setModalVoiceFeedback(`Heard "${spoken}" — say "yes, pay" or click Pay with Voice Lite.`);
      }
    };
    recognition.onerror = () => setModalListening(false);
    recognition.onend = () => setModalListening(false);

    try {
      recognition.start();
    } catch {
      setModalListening(false);
    }
  }

  const cartItemCount = cart.items.reduce((sum, item) => sum + (item.quantity || 0), 0);
  const quickPrompts = getQuickPrompts(profile.city);

  if (authLoading) {
    return (
      <div className="auth-gate">
        <div className="auth-loading" role="status">
          <span className="spinner" style={{ width: 24, height: 24 }} />
          <span>Loading Twiggy Genie…</span>
        </div>
      </div>
    );
  }

  if (!authUser) {
    return (
      <div className="auth-gate">
        <div className="auth-stack">
          <div className="auth-card">
            <div className="auth-logo">
              <GenieLampIcon />
            </div>
            <div className="auth-brand-name">Twiggy Genie</div>
            <span className="auth-badge">AI Voice Food Assistant</span>
            <h1 className="auth-title">Welcome to Twiggy Genie</h1>
            <p className="auth-subtitle">
              Order food naturally using your voice, preview live, and checkout seamlessly with
              Twiggy Lite Wallet.
            </p>
            {sessionError && <div className="inline-error">{sessionError}</div>}
            <button
              type="button"
              className="btn-google-gate"
              disabled={!isSupabaseConfigured}
              title={
                isSupabaseConfigured
                  ? "Sign in with Google via Supabase Auth"
                  : "Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY to enable Google Sign-In"
              }
              onClick={handleGoogleSignIn}
            >
              <GoogleIcon />
              <span>Sign in with Google</span>
            </button>
          </div>

          <div className="auth-features-grid" aria-label="Key features">
            <div className="auth-feature-pill">
              <span className="auth-feature-icon">
                <MicIcon />
              </span>
              <div>
                <div className="auth-feature-title">Voice Checkout</div>
                <div className="auth-feature-sub">Say &ldquo;yes, pay&rdquo; to complete order</div>
              </div>
            </div>

            <div className="auth-feature-pill">
              <span className="auth-feature-icon">
                <ClockIcon />
              </span>
              <div>
                <div className="auth-feature-title">Instant Delivery</div>
                <div className="auth-feature-sub">30–40 min hot &amp; fresh</div>
              </div>
            </div>

            <div className="auth-feature-pill">
              <span className="auth-feature-icon">
                <WalletIcon />
              </span>
              <div>
                <div className="auth-feature-title">Twiggy Lite Wallet</div>
                <div className="auth-feature-sub">One-tap ₹2,000 balance</div>
              </div>
            </div>

            <div className="auth-feature-pill">
              <span className="auth-feature-icon">
                <PinIcon />
              </span>
              <div>
                <div className="auth-feature-title">Serving Bengaluru&apos;s</div>
                <div className="auth-feature-sub">best kitchens</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="app-shell">
      {/* Header */}
      <header className="topbar">
        <div className="brand">
          <div className="brand-mark">
            <FlameIcon />
          </div>
          <div>
            <h1 className="brand-title">Twiggy Genie</h1>
            <div className="brand-status">
              <span className={`status-dot ${sessionState}`} />
              {sessionState === "ready" && `Ready · ${profile.city}`}
              {sessionState === "loading" && "Connecting session…"}
              {sessionState === "error" && "Session unavailable"}
            </div>
          </div>
        </div>

        <div className="profile-bar">
          <label className="pill-field">
            <span className="pill-label">City</span>
            <select
              className="pill-select"
              value={profile.city}
              onChange={(e) => setProfile({ ...profile, city: e.target.value })}
            >
              {CITIES.map((city) => (
                <option key={city} value={city}>
                  {city}
                </option>
              ))}
            </select>
          </label>

          <label className="pill-field">
            <span className="pill-label">Diet</span>
            <select
              className="pill-select"
              value={profile.diet}
              onChange={(e) => setProfile({ ...profile, diet: e.target.value })}
            >
              {DIETS.map((d) => (
                <option key={d.value} value={d.value}>
                  {d.label}
                </option>
              ))}
            </select>
          </label>

          <label className="pill-field">
            <span className="pill-label">Avoid</span>
            <input
              className="pill-input"
              placeholder="peanut"
              value={profile.allergens}
              onChange={(e) => setProfile({ ...profile, allergens: e.target.value })}
            />
          </label>

          <label className="pill-field">
            <span className="pill-label">₹</span>
            <input
              className="pill-input pill-input--budget"
              type="number"
              min="100"
              step="50"
              value={profile.budget}
              onChange={(e) => setProfile({ ...profile, budget: e.target.value })}
            />
          </label>

          <button
            type="button"
            className={`btn-voice-toggle ${voiceReply ? "active" : ""}`}
            disabled={!speechSynthSupported}
            aria-pressed={voiceReply}
            title={
              speechSynthSupported
                ? voiceReply
                  ? "Voice replies enabled (click to mute)"
                  : "Enable voice replies"
                : "Speech synthesis not supported in this browser"
            }
            onClick={toggleVoiceReply}
          >
            <SpeakerIcon muted={!voiceReply} />
            <span>{voiceReply ? "Voice On" : "Voice Off"}</span>
          </button>

          {authUser ? (
            <div className="user-chip" title={authUser.name}>
              {authUser.avatarUrl ? (
                <img className="user-avatar" src={authUser.avatarUrl} alt={authUser.name} />
              ) : (
                <span className="user-avatar-fallback" aria-hidden="true">
                  {authUser.name.charAt(0).toUpperCase()}
                </span>
              )}
              <span className="user-name">{authUser.name}</span>
              <button type="button" className="btn-signout" onClick={handleSignOut}>
                Sign Out
              </button>
            </div>
          ) : (
            <button
              type="button"
              className="btn-google-signin"
              disabled={!isSupabaseConfigured}
              title={
                isSupabaseConfigured
                  ? "Sign in with Google via Supabase Auth"
                  : "Set VITE_SUPABASE_URL and VITE_SUPABASE_ANON_KEY to enable Google Sign-In"
              }
              onClick={handleGoogleSignIn}
            >
              <GoogleIcon />
              <span>Sign in with Google</span>
            </button>
          )}

          <button
            type="button"
            className="btn-session"
            onClick={() => {
              stopSpeaking();
              initSession(profile);
            }}
            disabled={sessionState === "loading" || loading}
          >
            {sessionState === "loading" ? <span className="spinner" /> : "↻"}
            New Session
          </button>
        </div>
      </header>

      {/* Main Content */}
      <main className="main-grid">
        {/* Chat Column */}
        <section className="chat-stage" aria-label="Chat with Genie">
          {sessionState === "error" && (
            <div className="alert-banner" role="alert">
              <span>
                <strong>Session error:</strong> {sessionError}
              </span>
              <button type="button" className="btn-retry" onClick={() => initSession(profile)}>
                Retry
              </button>
            </div>
          )}

          <div className="chat-feed">
            {messages.length === 0 ? (
              <div className="hero-empty">
                <span className="hero-badge">
                  <SparkleIcon size={13} />
                  Safe AI Ordering · {profile.diet}
                  {profile.allergens.trim() ? ` · No ${profile.allergens}` : ""}
                </span>
                <h2>What are you craving in {profile.city}?</h2>
                <p className="hero-sub">
                  Pick a quick craving below or tell Genie your spice level, budget, and dish. Every
                  suggestion respects your diet and allergens automatically.
                </p>

                <div className="quick-grid">
                  {quickPrompts.map((p) => (
                    <button
                      key={p.title}
                      type="button"
                      className="quick-chip"
                      disabled={sessionState !== "ready" || loading}
                      onClick={() => sendChatText(p.text)}
                    >
                      <span className="quick-emoji" aria-hidden="true">
                        {p.emoji}
                      </span>
                      <span>
                        <span className="quick-title">{p.title}</span>
                        <span className="quick-sub">{p.sub}</span>
                      </span>
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              messages.map((m, idx) => (
                <div key={idx} className="msg-group">
                  <div className={`msg-row ${m.role}`}>
                    <div className={`avatar ${m.role}`} aria-hidden="true">
                      {m.role === "assistant" ? <SparkleIcon size={15} /> : "You"}
                    </div>
                    <div className="msg-content-col">
                      <div className={`bubble ${m.isError ? "error" : m.role}`}>
                        {m.isError && (
                          <div className="error-kicker">
                            {m.statusCode ? `Error · ${m.statusCode}` : "Request Failed"}
                          </div>
                        )}
                        {m.content}
                        {m.isError && m.retryPrompt && (
                          <div className="error-actions">
                            <button
                              type="button"
                              className="btn-retry"
                              disabled={loading}
                              onClick={() => handleRetry(m.retryPrompt, idx)}
                            >
                              ↻ Retry request
                            </button>
                          </div>
                        )}
                      </div>
                      <div className="msg-meta">
                        <span>{m.timestamp}</span>
                        {m.toolsUsed > 0 && (
                          <span className="meta-pill">
                            {m.toolsUsed} {m.toolsUsed === 1 ? "tool" : "tools"}
                          </span>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Chat Confirmation Card (hidden/completed once confirmation_id is used or cart is empty) */}
                  {m.orderPreview?.confirmation_id &&
                    !usedConfirmationIds[m.orderPreview.confirmation_id] &&
                    cart.items.length > 0 && (
                      <div className="chat-confirm-card">
                        <div className="chat-confirm-top">
                          <span
                            className={`voice-badge ${m.orderPreview.voice_pay_eligible ? "eligible" : "manual"}`}
                          >
                            {m.orderPreview.voice_pay_eligible
                              ? "⚡ Voice Pay Eligible (≤ ₹1,000)"
                              : "🔒 Manual Confirm Required (> ₹1,000)"}
                          </span>
                          <strong>Total: ₹{Number(m.orderPreview.total_amount).toFixed(2)}</strong>
                        </div>
                        <div className="confirm-actions">
                          {m.orderPreview.voice_pay_eligible && (
                            <button
                              type="button"
                              className="btn-voice-pay"
                              disabled={orderBusy}
                              onClick={() => handleConfirmOrder("voice_lite", m.orderPreview)}
                            >
                              ⚡ Pay with Voice Lite
                            </button>
                          )}
                          <button
                            type="button"
                            className="btn-cancel-confirm"
                            onClick={() => {
                              setHighValueAck(false);
                              setOrderPreview(m.orderPreview);
                            }}
                          >
                            Review & Confirm
                          </button>
                        </div>
                      </div>
                    )}

                  {/* Rich Dish Cards */}
                  {Array.isArray(m.dishes) && m.dishes.length > 0 && (
                    <div className="dishes-block">
                      {m.matchInfo?.match_type === "relaxed" && m.matchInfo.note && (
                        <div className="fallback-pill">
                          <span>{m.matchInfo.note}</span>
                          {Array.isArray(m.matchInfo.available_cities) &&
                            m.matchInfo.available_cities.length > 0 && (
                              <div className="city-switch-row">
                                {m.matchInfo.available_cities.slice(0, 3).map((city) => (
                                  <button
                                    key={city}
                                    type="button"
                                    className="btn-city-switch"
                                    onClick={() => handleSwitchCity(city, m.matchInfo.query)}
                                  >
                                    Switch to {city} →
                                  </button>
                                ))}
                              </div>
                            )}
                        </div>
                      )}

                      <div className="dish-grid">
                        {m.dishes.map((dish) => (
                          <DishCard
                            key={dish.id}
                            dish={dish}
                            onAdd={handleAddDish}
                            adding={addingDishId === dish.id}
                            added={Boolean(addedIds[dish.id])}
                          />
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              ))
            )}

            {loading && (
              <div className="msg-group">
                <div className="msg-row assistant">
                  <div className="avatar assistant" aria-hidden="true">
                    <SparkleIcon size={15} />
                  </div>
                  <div className="typing-pill">
                    <span className="dots" aria-hidden="true">
                      <span />
                      <span />
                      <span />
                    </span>
                    Finding the best safe matches…
                  </div>
                </div>
              </div>
            )}

            <div ref={feedEndRef} />
          </div>

          {/* Composer */}
          <div className="composer-area">
            {speaking && (
              <div className="speaking-bar" role="status">
                <span className="speaking-left">
                  <span className="wave-bars" aria-hidden="true">
                    <span />
                    <span />
                    <span />
                  </span>
                  Speaking…
                </span>
                <button type="button" className="btn-stop-speak" onClick={stopSpeaking}>
                  Stop
                </button>
              </div>
            )}
            <form
              className="composer-box"
              onSubmit={(e) => {
                e.preventDefault();
                sendChatText(input);
              }}
            >
              <input
                className="composer-input"
                placeholder={
                  listening
                    ? "Listening… speak your order (e.g. spicy veg biryani under 350)"
                    : `Ask Genie for dishes in ${profile.city} — e.g. "${quickPrompts[0].text}"`
                }
                value={input}
                onChange={(e) => setInput(e.target.value)}
                disabled={sessionState !== "ready" || loading}
              />
              <button
                type="button"
                className={`btn-mic ${listening ? "listening" : ""}`}
                disabled={!speechRecSupported || sessionState !== "ready" || loading}
                aria-label={listening ? "Stop voice input" : "Start voice input"}
                aria-pressed={listening}
                title={
                  !speechRecSupported
                    ? "Voice input not supported in this browser"
                    : listening
                      ? "Listening… click to stop"
                      : "Speak your order (en-IN)"
                }
                onClick={toggleMic}
              >
                <MicIcon />
              </button>
              <button
                type="submit"
                className="btn-send"
                disabled={sessionState !== "ready" || loading || !input.trim()}
              >
                {loading ? <span className="spinner" /> : <SendIcon />}
                <span>Send</span>
              </button>
            </form>
            <div className="composer-foot">
              <span>Connected to {API_BASE}</span>
              <span>35s timeout · Always asks before placing order</span>
            </div>
          </div>
        </section>

        {/* Right Sidebar: Live Cart + Collapsible Tool Trace Pill */}
        <aside className="sidebar" aria-label="Cart and tools">
          <div className="glass-card">
            <div className="card-head">
              <h2 className="card-title">
                <CartIcon />
                Live Cart
                <span className={`count-pill ${cartItemCount > 0 ? "hot" : ""}`}>
                  {cartItemCount}
                </span>
              </h2>
              {cart.items.length > 0 && (
                <button
                  type="button"
                  className="btn-link-muted"
                  disabled={cartBusy}
                  onClick={handleClearCart}
                >
                  Clear
                </button>
              )}
            </div>

            <div className="wallet-pill" aria-label="Twiggy Lite Wallet balance">
              <span>⚡ Twiggy Lite Wallet</span>
              <strong>₹{Number(walletBalance).toFixed(0)}</strong>
            </div>

            {cartError && <div className="inline-error">{cartError}</div>}

            {placedOrder && (() => {
              const steps = [
                { key: "placed", label: "Placed" },
                { key: "accepted", label: "Accepted" },
                { key: "preparing", label: "Preparing" },
                { key: "out_for_delivery", label: "Out for Delivery" },
                { key: "delivered", label: "Delivered" },
              ];
              const normalized = placedOrder.status === "confirmed" ? "placed" : placedOrder.status;
              const currentIdx = Math.max(0, steps.findIndex((s) => s.key === normalized));
              const isDelivered = normalized === "delivered";
              return (
                <div className={`placed-card ${isDelivered ? "delivered" : ""}`} role="status">
                  <div className="tracker-head">
                    <span className="placed-title">
                      {isDelivered ? "✓ Order Delivered!" : "🛵 Live Order Tracker"}
                    </span>
                    <span className={`tracker-badge ${isDelivered ? "done" : ""}`}>
                      {steps[currentIdx]?.label || placedOrder.status}
                    </span>
                  </div>
                  <div className="tracker-steps" aria-label="Order progress">
                    {steps.map((step, i) => {
                      const cls =
                        i < currentIdx || (isDelivered && i === currentIdx)
                          ? "completed"
                          : i === currentIdx
                            ? "active"
                            : "";
                      return (
                        <div key={step.key} className={`tracker-step ${cls}`}>
                          <div className="tracker-bar" />
                          <span className="tracker-label">{step.label}</span>
                        </div>
                      );
                    })}
                  </div>
                  <div className="placed-meta">
                    Order: {placedOrder.id}
                    <br />
                    Total: ₹{Number(placedOrder.total_amount).toFixed(2)}
                    {!isDelivered && " · Updating every 5s"}
                  </div>
                </div>
              );
            })()}

            {cart.items.length === 0 ? (
              !placedOrder && (
                <div className="cart-empty">
                  <span className="cart-empty-icon" aria-hidden="true">
                    🍽️
                  </span>
                  <strong>Your bag is empty</strong>
                  <span>Tap “+ Add to Cart” on any dish card to start building your order.</span>
                </div>
              )
            ) : (
              <>
                <div className="cart-items">
                  {cart.items.map((item) => (
                    <div key={item.dish_id} className="cart-row">
                      <div className="cart-row-info">
                        <div className="cart-row-name">{item.name}</div>
                        <div className="cart-row-price">₹{Number(item.unit_price).toFixed(0)} each</div>
                      </div>
                      <div className="cart-row-right">
                        <div className="stepper">
                          <button
                            type="button"
                            className="step-btn"
                            aria-label={`Remove one ${item.name}`}
                            disabled={cartBusy}
                            onClick={() => updateCartQty(item.dish_id, item.quantity - 1)}
                          >
                            −
                          </button>
                          <span className="step-qty">{item.quantity}</span>
                          <button
                            type="button"
                            className="step-btn"
                            aria-label={`Add one ${item.name}`}
                            disabled={cartBusy}
                            onClick={() => updateCartQty(item.dish_id, item.quantity + 1)}
                          >
                            +
                          </button>
                        </div>
                        <span className="cart-row-sub">₹{Number(item.subtotal).toFixed(0)}</span>
                      </div>
                    </div>
                  ))}
                </div>

                <div className="bill-box">
                  <div className="bill-line">
                    <span>Item Subtotal</span>
                    <span>₹{Number(cart.total_amount).toFixed(2)}</span>
                  </div>
                  <div className="bill-line">
                    <span>Delivery Fee</span>
                    <span className="bill-free">FREE</span>
                  </div>
                  <div className="bill-total">
                    <span>To Pay</span>
                    <span className="bill-total-val">₹{Number(cart.total_amount).toFixed(2)}</span>
                  </div>
                </div>

                <button
                  type="button"
                  className="btn-order"
                  disabled={orderBusy || sessionState !== "ready"}
                  onClick={handlePreviewOrder}
                >
                  {orderBusy ? (
                    <>
                      <span className="spinner" />
                      Preparing…
                    </>
                  ) : (
                    `Place Order · ₹${Number(cart.total_amount).toFixed(0)}`
                  )}
                </button>
              </>
            )}
          </div>

          {/* Compact Collapsible Tool-Call Trace Drawer */}
          <div className="trace-drawer">
            <button
              type="button"
              className="trace-toggle"
              aria-expanded={traceOpen}
              onClick={() => setTraceOpen((v) => !v)}
            >
              <span className="trace-toggle-left">
                <span aria-hidden="true">🛠️</span>
                <span>Tool Trace</span>
                <span className={`count-pill ${toolTrace.length > 0 ? "hot" : ""}`}>
                  {toolTrace.length}
                </span>
              </span>
              <ChevronIcon open={traceOpen} />
            </button>

            {traceOpen && (
              <div className="trace-content">
                {toolTrace.length === 0 ? (
                  <div style={{ fontSize: "0.78rem", color: "var(--text-muted)" }}>
                    Tool calls from the latest turn appear here.
                  </div>
                ) : (
                  toolTrace.map((t, idx) => (
                    <details key={`${t.tool}-${idx}`} className="trace-item" open={idx === toolTrace.length - 1}>
                      <summary>
                        <span className={`trace-badge ${getToolCategory(t.tool)}`}>{t.tool}</span>
                        <span style={{ fontSize: "0.7rem", color: "var(--text-muted)" }}>#{idx + 1}</span>
                      </summary>
                      <pre className="trace-code">
                        {`args: ${formatJson(t.args)}`}
                        {t.result != null ? `\n\nresult: ${formatJson(t.result)}` : ""}
                      </pre>
                    </details>
                  ))
                )}
              </div>
            )}
          </div>
        </aside>
      </main>
      {/* Order Preview / Confirmation Modal */}
      {orderPreview && (
        <div
          className="modal-backdrop"
          role="dialog"
          aria-modal="true"
          aria-labelledby="order-modal-title"
          onClick={(e) => {
            if (e.target === e.currentTarget && !orderBusy) closeOrderModal();
          }}
        >
          <div className="modal-card">
            <div className="modal-header">
              <div>
                <h2 id="order-modal-title" className="modal-title">
                  Order Preview & Confirmation
                </h2>
                <div className="modal-sub">Review your items before placing the order</div>
              </div>
              <button
                type="button"
                className="modal-close"
                aria-label="Close modal"
                disabled={orderBusy}
                onClick={closeOrderModal}
              >
                ✕
              </button>
            </div>

            <div className="modal-items">
              {(orderPreview.items || []).map((item) => (
                <div key={item.dish_id} className="modal-item-row">
                  <span>
                    {item.quantity}× {item.name}
                  </span>
                  <strong>₹{Number(item.subtotal).toFixed(2)}</strong>
                </div>
              ))}
            </div>

            <div className="bill-box">
              <div className="bill-total" style={{ borderTop: "none", paddingTop: 0, marginTop: 0 }}>
                <span>Total Payable</span>
                <span className="bill-total-val">₹{Number(orderPreview.total_amount).toFixed(2)}</span>
              </div>
              <div style={{ marginTop: 8 }}>
                <span
                  className={`voice-badge ${orderPreview.voice_pay_eligible ? "eligible" : "manual"}`}
                >
                  {orderPreview.voice_pay_eligible
                    ? "⚡ Voice Pay Eligible (≤ ₹1,000)"
                    : "🔒 Manual Confirm Required (> ₹1,000)"}
                </span>
              </div>
            </div>

            <div className="modal-conf-id">confirmation_id: {orderPreview.confirmation_id}</div>

            {orderPreview.requires_high_value_reconfirm && (
              <div className="modal-warning">
                <div>
                  <strong>High-Value Order (&gt; ₹2,000):</strong> Extra confirmation is required by
                  safety guardrails.
                </div>
                <label className="modal-check">
                  <input
                    type="checkbox"
                    checked={highValueAck}
                    onChange={(e) => setHighValueAck(e.target.checked)}
                  />
                  <span>I explicitly confirm placing this ₹{Number(orderPreview.total_amount).toFixed(2)} order</span>
                </label>
              </div>
            )}

            {(modalListening || modalVoiceFeedback) && (
              <div className={`modal-voice-status ${modalListening ? "listening" : ""}`} role="status">
                {modalListening && <span className="modal-voice-dot" aria-hidden="true" />}
                <span>
                  {modalListening
                    ? modalVoiceFeedback || "Listening… say 'do the payment' or 'yes, pay'"
                    : modalVoiceFeedback}
                </span>
              </div>
            )}

            <div className="confirm-actions">
              <button
                type="button"
                className="btn-cancel-confirm"
                disabled={orderBusy}
                onClick={closeOrderModal}
              >
                Cancel
              </button>
              {orderPreview.voice_pay_eligible && (
                <>
                  <button
                    type="button"
                    className="btn-voice-pay"
                    disabled={orderBusy}
                    onClick={() => handleConfirmOrder("voice_lite")}
                  >
                    {orderBusy ? "Paying…" : "⚡ Pay with Voice Lite"}
                  </button>
                  <button
                    type="button"
                    className={`modal-mic-btn ${modalListening ? "listening" : ""}`}
                    disabled={!speechRecSupported || orderBusy}
                    aria-label={modalListening ? "Stop voice confirmation" : "Confirm payment by voice"}
                    aria-pressed={modalListening}
                    title={
                      !speechRecSupported
                        ? "Voice input not supported in this browser"
                        : modalListening
                          ? "Listening… click to stop"
                          : "Speak to confirm Voice Lite payment (en-IN)"
                    }
                    onClick={toggleModalMic}
                  >
                    <MicIcon />
                  </button>
                </>
              )}
              <button
                type="button"
                className="btn-confirm"
                disabled={
                  orderBusy || (Boolean(orderPreview.requires_high_value_reconfirm) && !highValueAck)
                }
                onClick={() => handleConfirmOrder("manual_confirm")}
              >
                {orderBusy ? "Placing Order…" : "Confirm Order"}
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
