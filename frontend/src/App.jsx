import { useState, useEffect, useRef } from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend, LineChart, Line, AreaChart, Area } from "recharts";
import CytoscapeComponent from "react-cytoscapejs";
import ReactMarkdown from "react-markdown";
import ScenarioCatalog from "./ScenarioCatalog";
import ScenarioAuthoringWorkspace from "./ScenarioAuthoringWorkspace";
import ConversationalCreator from "./ConversationalCreator";

const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:5050";
/** Το browser STT συχνά χωρίζει «2024» σε «20 24» — ενώνουμε πριν σταλεί στο backend. */
function normalizeTranscriptYearDigits(text) {
  if (!text) return text;
  return text.replace(/20[\s\u00A0\u2009]+(\d)(\d)(?!\d)/g, "20$1$2");
}

/**
 * Πολλαπλά alternatives (όπου υποστηρίζεται): προτιμάμε μεταγραφή που περιέχει έτος 202x/2018+.
 */
function pickBestSpeechTranscript(results) {
  const alts = results[0];
  if (!alts || alts.length === 0) return "";
  let best = alts[0].transcript;
  let bestScore = -1;
  for (let i = 0; i < alts.length; i++) {
    const t = normalizeTranscriptYearDigits(alts[i].transcript);
    const conf = typeof alts[i].confidence === "number" ? alts[i].confidence : 0;
    let bonus = 0;
    if (/\b20[2-3][0-9]\b/.test(t)) bonus += 2;
    else if (/\b201[89]\b/.test(t) || /\b202[0-9]\b/.test(t)) bonus += 1.5;
    const score = conf + bonus;
    if (score > bestScore) {
      bestScore = score;
      best = t;
    }
  }
  return best;
}

export default function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [userName, setUserName] = useState(localStorage.getItem("userName") || "");
  const [showTools, setShowTools] = useState(false);
  const [showChart, setShowChart] = useState(false);
  const [showGraph, setShowGraph] = useState(false);
  const [showImage, setShowImage] = useState(false);
  const [imageUrl, setImageUrl] = useState("");
  const [chartData, setChartData] = useState([]);
  const [graphElements, setGraphElements] = useState([]);
  const [isListening, setIsListening] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const [streamingText, setStreamingText] = useState("");
  const [showLabs, setShowLabs] = useState(false);
  const [labData, setLabData] = useState([]);
  const [vitals, setVitals] = useState(null);
  const [oscReport, setOscReport] = useState(null);
  const [showOscReport, setShowOscReport] = useState(false);
  
  // Media RAG States
  const [showVideo, setShowVideo] = useState(false);
  const [videoUrl, setVideoUrl] = useState("");
  const [showMediaUpload, setShowMediaUpload] = useState(false);
  const [mediaFile, setMediaFile] = useState(null);
  const [mediaDescription, setMediaDescription] = useState("");
  
  // Privacy Switch
  const [isWebSearchEnabled, setIsWebSearchEnabled] = useState(false);

  // Top-level view mode: 'simulation' | 'catalog' | 'authoring'
  const [appView, setAppView] = useState('simulation');
  const [authoringScenarioId, setAuthoringScenarioId] = useState(null);
  const recognitionRef = useRef(null);
  const abortControllerRef = useRef(null);
  const messagesEndRef = useRef(null);
  // Buffer που συγκεντρώνει tokens και μιλάει sentence-by-sentence κατά το streaming
  const ttsBufferRef = useRef("");
  // Auto-scroll
  useEffect(() => {
    if (messagesEndRef.current) {
      messagesEndRef.current.scrollIntoView({ behavior: "smooth" });
    }
  }, [messages, streamingText]);

  // Extract Vitals from messages
  useEffect(() => {
    if (messages.length === 0) {
      setVitals(null);
      return;
    }
    
    // Look at the most recent bot message to find vitals
    const lastBotMsg = [...messages].reverse().find(m => m.role === "bot");
    if (lastBotMsg) {
      const text = lastBotMsg.text;
      const bpMatch = text.match(/BP:\s*(\d{2,3}\/\d{2,3})/i);
      const hrMatch = text.match(/HR:\s*(\d{2,3})/i);
      const spo2Match = text.match(/SpO2:\s*(\d{2,3}%?)/i);
      const rrMatch = text.match(/RR:\s*(\d{1,2})/i);
      const tempMatch = text.match(/Temp:\s*(\d{2}\.\d(?:°C)?)/i);

      if (bpMatch || hrMatch || spo2Match || rrMatch || tempMatch) {
        setVitals(prev => ({
          bp: bpMatch ? bpMatch[1] : prev?.bp,
          hr: hrMatch ? hrMatch[1] : prev?.hr,
          spo2: spo2Match ? spo2Match[1] : prev?.spo2,
          rr: rrMatch ? rrMatch[1] : prev?.rr,
          temp: tempMatch ? tempMatch[1] : prev?.temp
        }));
      }
    }
  }, [messages]);

  // Global push-to-talk: κρατάω πατημένο το αριστερό κλικ οπουδήποτε
  useEffect(() => {
    let holdTimer;

    const handleMouseDown = (e) => {
      // 0 = αριστερό κουμπί
      if (e.button !== 0) return;

      // Αν μιλάει ή επεξεργάζεται, το κλικ σταματάει τα πάντα
      // ΕΞΑΙΡΕΣΗ: Αν το κλικ είναι πάνω σε κάποιο κουμπί (π.χ. κλείσιμο chart), μην σταματάς
      if (isProcessing || window.speechSynthesis.speaking) {
        // ΕΞΑΙΡΕΣΗ: Αν το κλικ είναι πάνω σε κάποιο modal (fixed) ή κουμπί, μην σταματάς
        if (e.target.closest('.fixed') || e.target.closest('button')) return;
        
        console.log("[TTS] Stopping speech/processing via click");
        stopProcessing();
        return;
      }

      if (isListening) return;

      // ξεκινά ακρόαση μόνο αν κρατηθεί πατημένο > 300ms
      holdTimer = setTimeout(() => {
        console.log("[SPEECH] startListening from mousedown");
        startListening();
      }, 300);
    };

    const handleMouseUp = (e) => {
      if (e.button !== 0) return;
      clearTimeout(holdTimer);

      // αν είμαστε σε listening mode, σταμάτα και άσε το onresult/onend να τρέξουν
      if (isListening) {
        console.log("[SPEECH] mouseup → stopListening");
        stopListening();
      }
    };

    window.addEventListener("mousedown", handleMouseDown);
    window.addEventListener("mouseup", handleMouseUp);

    return () => {
      window.removeEventListener("mousedown", handleMouseDown);
      window.removeEventListener("mouseup", handleMouseUp);
      clearTimeout(holdTimer);
    };
  }, [isListening, isProcessing]);

    /** Επιλέγει την καλύτερη διαθέσιμη γυναικεία αγγλική φωνή */
  const pickFemaleVoice = () => {
    const voices = speechSynthesis.getVoices();

    // Σειρά προτεραιότητας: πιο φυσικές/neural πρώτα
    const preferred = [
      "Google US English",          // Chrome — πολύ φυσική
      "Microsoft Aria Online (Natural) - English (United States)",
      "Microsoft Jenny Online (Natural) - English (United States)",
      "Microsoft Emma Online (Natural) - English (United States)",
      "Microsoft Michelle Online (Natural) - English (United States)",
      "Microsoft Clara Online (Natural) - English (Canada)",
      "Microsoft Natasha Online (Natural) - English (Australia)",
      "Microsoft Libby Online (Natural) - English (United Kingdom)",
      "Samantha",                    // macOS/iOS
      "Karen",                       // macOS Australian
      "Moira",                       // macOS Irish
      "Microsoft Zira Desktop - English (United States)", // Windows built-in
      "Microsoft Eva Mobile - English (United States)",
    ];

    for (const name of preferred) {
      const v = voices.find((v) => v.name === name);
      if (v) return v;
    }

    // Fallback: οποιαδήποτε en-US γυναικεία φωνή
    const enFemale = voices.find(
      (v) => v.lang.startsWith("en") && /female|woman|zira|aria|jenny|emma|natasha|karen|moira|samantha|libby|clara|michelle/i.test(v.name)
    );
    if (enFemale) return enFemale;

    // Fallback: οποιαδήποτε en-US φωνή
    return voices.find((v) => v.lang === "en-US") || null;
  };

  const speak = (text) => {
    if (!text) return;

    // Ακύρωσε οτιδήποτε παίζει ήδη
    speechSynthesis.cancel();

    // Αφαίρεσε emoji
    const emojiFree = text.replace(/[\p{Emoji_Presentation}\p{Extended_Pictographic}]/gu, "");
    // Αφαίρεσε markdown σύμβολα (**, *, #, `, ~, _)
    const noMarkdown = emojiFree
      .replace(/#{1,6}\s*/g, "")
      .replace(/\*{1,2}([^*]+)\*{1,2}/g, "$1")
      .replace(/_{1,2}([^_]+)_{1,2}/g, "$1")
      .replace(/`([^`]*)`/g, "$1")
      .replace(/~~([^~]*)~~/g, "$1")
      .replace(/[*_`~#]/g, "");

    const cleaned = noMarkdown.replace(/\s+/g, " ").trim();
    if (!cleaned) return;

    const doSpeak = () => {
      const voice = pickFemaleVoice();
      // Σπάσε σε προτάσεις — αποφεύγει Chrome TTS bug με μεγάλα κείμενα
      const sentences = cleaned.match(/[^.!?;]+[.!?;]*/g) || [cleaned];
      sentences.forEach((sentence) => {
        const s = sentence.trim();
        if (!s) return;
        const utterance = new SpeechSynthesisUtterance(s);
        utterance.lang = "en-US";
        utterance.pitch = 1.1;
        utterance.rate = 0.92;
        if (voice) utterance.voice = voice;
        speechSynthesis.speak(utterance);
      });
    };

    // Οι φωνές φορτώνουν async — αν δεν είναι έτοιμες, περίμενε
    if (speechSynthesis.getVoices().length > 0) {
      doSpeak();
    } else {
      speechSynthesis.onvoiceschanged = () => {
        speechSynthesis.onvoiceschanged = null;
        doSpeak();
      };
    }
  };
  const addMessage = (role, text, options = null, question = null) => {
    if (!text && !options && !question) return;
    console.log(`[UI] Adding message: role=${role}, text=${text ? text.substring(0, 50) : ""}...`);
    setMessages((prev) => [...prev, { role, text, options, question }]);
  };
  // Escape markdown list syntax (numbers at start of line followed by period)
  const escapeMarkdownLists = (text) => {
    if (!text) return "";
    // Escape "123." at start of line to prevent list interpretation
    return text.replace(/^(\d+)\./gm, "$1\\.");
  };
  // Ensure complete sentences
  const ensureCompleteText = (text) => {
    if (!text) return "";
    let t = text.trim();
    
    // Αν είναι μόνο αριθμός (π.χ. "2008", "56989"), επέστρεψέ το όπως είναι
    if (/^\d+$/.test(t)) {
      return t;
    }
    
    // Αν είναι αριθμός με κείμενο (π.χ. "Έχεις 2008 αρχές"), επέστρεψέ το
    if (/^\d+\s+\S/.test(t) || /\S\s+\d+$/.test(t)) {
      return t.endsWith('.') ? t : t + '.';
    }
    
    t = t.replace(/^\s*(Απάντηση|Συμπέρασμα)\s*[:\-]\s*/i, "");
    t = t.replace(/^\s*\d+[\.\)]\s*/, "");
    
    // Αφαίρεση markdown στο τέλος που μπορεί να μπερδέψει το regex
    const cleanEnd = t.replace(/[*_`~]+$/, "").trim();
    if (/[.!;?]$/.test(cleanEnd)) return t;
    
    const lastPeriod = t.lastIndexOf(".");
    const lastGreekQuestion = t.lastIndexOf(";");
    const lastEnglishQuestion = t.lastIndexOf("?");
    const lastExclaim = t.lastIndexOf("!");
    
    const cut = Math.max(lastPeriod, lastGreekQuestion, lastEnglishQuestion, lastExclaim);
    if (cut > t.length * 0.3) {
      return t.slice(0, cut + 1);
    }
    return t.replace(/[,;:\-\s]+$/, "") + ".";
  };

  // =========================================================================
  // STREAMING QUESTION HANDLER (FIXED)
  // =========================================================================
  /**
   * Εξάγει και μιλάει κάθε ολοκληρωμένη πρόταση από το ttsBuffer.
   * Αφήνει ό,τι δεν έχει τελεία/ερωτηματικό/θαυμαστικό στο buffer.
   */
  const flushTTSSentences = (finalFlush = false) => {
    const buf = ttsBufferRef.current;
    if (!buf.trim()) return;

    if (finalFlush) {
      const s = buf.trim();
      if (s) speakSentence(s);
      ttsBufferRef.current = "";
      return;
    }

    // Only flush on strong boundaries: . ! ? \n
    const boundaryRe = /[.!?\n]/g;
    let lastIdx = -1;
    let m;
    while ((m = boundaryRe.exec(buf)) !== null) {
      lastIdx = m.index;
    }

    // Safety Trigger: If the buffer is getting too long (>150 chars)
    // and we still don't have a full sentence, flush at the last weak boundary.
    if (lastIdx === -1) {
      if (buf.length > 150) {
        const weakBoundaryRe = /[,:; ]/g;
        let weakIdx = -1;
        let wm;
        while ((wm = weakBoundaryRe.exec(buf)) !== null) {
          weakIdx = wm.index;
        }

        if (weakIdx > 80) {
          const toSpeak = buf.slice(0, weakIdx + 1).trim();
          ttsBufferRef.current = buf.slice(weakIdx + 1);
          speakSentence(toSpeak);
        }
      }
      return;
    }

    const toSpeak = buf.slice(0, lastIdx + 1).trim();
    const remaining = buf.slice(lastIdx + 1);
    ttsBufferRef.current = remaining;

    if (toSpeak) speakSentence(toSpeak);
  };

  /** Μιλάει ένα κομμάτι κειμένου χωρίς να ακυρώσει ό,τι παίζει ήδη (χρήση queue) */
  const speakSentence = (text) => {
    if (!text.trim()) return;
    const noMarkdown = text
      .replace(/#{1,6}\s*/g, "")
      .replace(/\*{1,2}([^*]+)\*{1,2}/g, "$1")
      .replace(/_{1,2}([^_]+)_{1,2}/g, "$1")
      .replace(/`([^`]*)`/g, "$1")
      .replace(/[*_`~#]/g, "")
      .replace(/[\p{Emoji_Presentation}\p{Extended_Pictographic}]/gu, "")
      .replace(/\s+/g, " ")
      .trim();
    if (!noMarkdown) return;

    const doQ = () => {
      const voice = pickFemaleVoice();
      const utterance = new SpeechSynthesisUtterance(noMarkdown);
      utterance.lang = "en-US";
      utterance.pitch = 1.1;
      utterance.rate = 0.92;
      if (voice) utterance.voice = voice;
      speechSynthesis.speak(utterance); // queue — ΔΕΝ κάνει cancel
    };

    if (speechSynthesis.getVoices().length > 0) {
      doQ();
    } else {
      speechSynthesis.onvoiceschanged = () => { speechSynthesis.onvoiceschanged = null; doQ(); };
    }
  };

  const handleQuestionStream = async (questionText, options = {}) => {
    if (!questionText.trim()) return;
    const { fromVoice = false } = options;

    setInput("");
    setIsProcessing(true);
    setStreamingText("");
    speechSynthesis.cancel();       // Σταμάτα τυχόν ομιλία από προηγούμενη ερώτηση
    ttsBufferRef.current = "";      // Καθάρισε το sentence buffer

    abortControllerRef.current = new AbortController();

    let fullText = "";
    let buffer = ""; // Buffer for partial SSE messages
    let tokenCount = 0;

    try {
      console.log("[UI] Fetching /ask_stream...");
      const response = await fetch(`${API_BASE_URL}/ask_stream`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ 
          question: questionText, 
          history: messages.slice(-10),
          from_voice: fromVoice,
          webSearch: isWebSearchEnabled
        }),
        signal: abortControllerRef.current.signal,
      });

      if (!response.ok) {
        throw new Error(`HTTP error: ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();

      while (true) {
        const { value, done } = await reader.read();
        if (done) {
          console.log("[UI] Stream ended");
          break;
        }

        // Add new chunk to buffer
        buffer += decoder.decode(value, { stream: true });
        
        // Process complete SSE messages (ending with \n\n)
        const messages_raw = buffer.split("\n\n");
        
        // Keep the last incomplete message in buffer
        buffer = messages_raw.pop() || "";

        for (const msg of messages_raw) {
          const lines = msg.split("\n");
          
          for (let line of lines) {
            line = line.trim();
            if (!line.startsWith("data:")) continue;

            try {
              // Remove "data:" prefix (with or without space)
              const jsonStr = line.replace(/^data:\s*/, "");
              if (!jsonStr) continue;
              
              console.log("[UI] Parsing SSE:", jsonStr.substring(0, 100));
              const data = JSON.parse(jsonStr);

              if (data.type === "start") {
                console.log("[UI] Stream started, intent:", data.intent);
              } else if (data.type === "token") {
                const content = data.content || "";
                fullText += content;
                // Πρόσθεσε στο TTS buffer και μίλα αν βρούμε ολοκληρωμένη πρόταση
                ttsBufferRef.current += content;
                flushTTSSentences(false);
                
                // Chunk-based rendering: avoid React re-rendering every token
                tokenCount++;
                if (tokenCount % 6 === 0) {
                  setStreamingText(fullText);
                  await new Promise(r => setTimeout(r, 20));
                }
              } else if (data.type === "action") {
                // Handle graph/chart actions
                const actionData = data.data;
                if (actionData?.action === "show_chart") {
                  setChartData(actionData.data || []);
                  setShowChart(true);
                  if (actionData.text) {
                    addMessage("bot", actionData.text);
                    speakSentence(actionData.text);
                  }
                } else if (actionData?.action === "show_graph") {
                  setGraphElements(actionData.data || []);
                  setShowGraph(true);
                  if (actionData.text) {
                    addMessage("bot", actionData.text);
                    speakSentence(actionData.text);
                  }
                } else if (actionData?.action === "show_image") {
                  setImageUrl(actionData.url || "");
                  setShowImage(true);
                  if (actionData.text) {
                    addMessage("bot", actionData.text);
                    speakSentence(actionData.text);
                  }
                } else if (actionData?.action === "show_video") {
                  setVideoUrl(actionData.url || "");
                  setShowVideo(true);
                  if (actionData.text) {
                    addMessage("bot", actionData.text);
                    speakSentence(actionData.text);
                  }
                } else if (actionData?.action === "show_labs") {
                  setLabData(actionData.data || []);
                  setShowLabs(true);
                  if (actionData.text) {
                    addMessage("bot", actionData.text);
                    speakSentence(actionData.text);
                  }
                } else if (actionData?.action === "update_vitals") {
                  // Direct mathematical vitals update from Physiology Engine
                  const v = actionData.vitals;
                  if (v) {
                    setVitals(prev => ({
                      ...prev,
                      hr: String(v.hr),
                      bp: v.bp,
                      spo2: v.spo2,
                      rr: String(v.rr),
                      temp: v.temp,
                      status: v.status,
                    }));
                  }
                } else if (actionData?.action === "simulation_node") {
                  // Graph simulation node — display narrative and clinical question
                  console.log("[UI] Simulation node received:", actionData.node_id);
                  
                  // Commit the streamed text first to avoid duplicates
                  if (fullText.trim()) {
                    const cleaned = ensureCompleteText(fullText);
                    addMessage("bot", cleaned);
                    fullText = "";
                    setStreamingText("");
                  }
                  
                  // Render ONLY question and options if they exist
                  if (actionData.question || actionData.options) {
                    addMessage("bot", "", actionData.options, actionData.question);
                    if (actionData.question) speakSentence(actionData.question);
                  }
                } else if (actionData?.action === "show_osce_report") {
                  if (actionData.report && !actionData.report.error) {
                    setOscReport(actionData.report);
                    setShowOscReport(true);
                  } else {
                    addMessage("bot", "Could not generate OSCE report. " + (actionData.report?.error || ""));
                  }
                }
              } else if (data.type === "end") {
                console.log("[UI] End event received, fullText:", fullText);
                // Μίλα ό,τι απέμεινε στο buffer (τελευταία ατελής πρόταση)
                flushTTSSentences(true);
                if (fullText.trim()) {
                  const cleaned = ensureCompleteText(fullText);
                  if (cleaned) addMessage("bot", cleaned);
                }
                setStreamingText("");
                fullText = "";
              } else if (data.type === "error") {
                console.error("[UI] Error from server:", data.content);
                addMessage("bot", `[Error] ${data.content}`);
                setStreamingText("");
              }
            } catch (e) {
              console.error("[UI] JSON parse error:", e, "Line:", line);
            }
          }
        }
      }

      // Handle any remaining text if stream ended without "end" event
      if (fullText && !streamingText) {
        console.log("[UI] Handling remaining text after stream end");
        const cleaned = ensureCompleteText(fullText);
        if (cleaned) {
          addMessage("bot", cleaned);
          speak(cleaned);
        }
      }

    } catch (error) {
      if (error.name === "AbortError") {
        addMessage("bot", "✅ Το ερώτημα ακυρώθηκε.");
      } else {
        console.error("[UI] Streaming error:", error);
        await handleQuestionFallback(questionText, options);
      }
    } finally {
      setIsProcessing(false);
      setStreamingText("");
      abortControllerRef.current = null;
    }
  };

  // =========================================================================
  // FALLBACK (NON-STREAMING) HANDLER
  // =========================================================================
  const handleQuestionFallback = async (questionText, options = {}) => {
    const { fromVoice = false } = options;
    console.log("[UI] Using fallback /ask endpoint");
    try {
      const res = await fetch(`${API_BASE_URL}/ask`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ 
          question: questionText, 
          history: messages.slice(-10),
          from_voice: fromVoice 
        })
      });

      const data = await res.json();

      if (data.action === "show_chart") {
        setChartData(data.data || []);
        setShowChart(true);
        if (data.text) {
          addMessage("bot", data.text);
          speak(data.text);
        }
        return;
      }

      if (data.action === "show_graph") {
        const elements = Array.isArray(data.data) ? data.data : [];
        if (elements.length === 0) {
          addMessage("bot", "⚠️ Δεν υπάρχουν δεδομένα για το γράφημα.");
          return;
        }
        setGraphElements(elements);
        setShowGraph(true);
        if (data.text) {
          addMessage("bot", data.text);
          speak(data.text);
        }
        return;
      }

      const responseText = data.text || data.result || "⚠️ Δεν δόθηκε απάντηση.";
      addMessage("bot", responseText);
      speak(responseText);
    } catch (error) {
      console.error("[UI] Fallback error:", error);
      addMessage("bot", "❌ Σφάλμα σύνδεσης με τον server.");
    }
  };

  // =========================================================================
  // MAIN HANDLER
  // =========================================================================
  const handleQuestionSend = async (questionText, options = {}) => {
    if (!questionText.trim()) return;
    addMessage("user", questionText);
    await handleQuestionStream(questionText, options);
  };

  // =========================================================================
  // STOP PROCESSING
  // =========================================================================
  const stopProcessing = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
    }
    speechSynthesis.cancel();
    setIsProcessing(false);
    setStreamingText("");
  };

  // =========================================================================
  // SPEECH HANDLER
  // =========================================================================
  const handleSpeech = (speech) => {
    const normalized = speech.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    
    if (normalized.includes("γεια") || normalized.includes("καλημερα") || normalized.includes("καλησπερα")) {
      const hour = new Date().getHours();
      const greeting = hour < 12 ? "Καλημέρα" : "Καλησπέρα";
      const response = userName ? `${greeting} ${userName}!` : `${greeting}! Πώς σε λένε;`;
      speak(response);
      addMessage("bot", response);
      return;
    }

    if (normalized.startsWith("με λενε")) {
      const name = speech.toLowerCase().replace(/^με λ[εέ]νε\s*/i, "").trim();
      setUserName(name);
      localStorage.setItem("userName", name);
      const response = `Χάρηκα ${name}! Πώς μπορώ να βοηθήσω;`;
      speak(response);
      addMessage("bot", response);
      return;
    }

    if (normalized.includes("σταματα") || normalized.includes("σταματησε")) {
      stopProcessing();
      return;
    }

    if (normalized.includes("καθαρισε")) {
      setMessages([]);
      speak("Καθάρισα την οθόνη.");
      return;
    }

    handleQuestionSend(speech, { fromVoice: true });
  };

  // =========================================================================
  // MEDIA RAG UPLOAD
  // =========================================================================
  const handleMediaUploadSubmit = async () => {
    if (!mediaFile || !mediaDescription.trim()) {
      alert("Please provide both a file and a clinical description.");
      return;
    }
    
    setIsProcessing(true);
    const formData = new FormData();
    formData.append("file", mediaFile);
    formData.append("description", mediaDescription);

    try {
      const res = await fetch(`${API_BASE_URL}/upload_media`, {
        method: "POST",
        body: formData
      });
      const data = await res.json();
      
      if (res.ok) {
        let successMsg = `✅ ${data.message}`;
        if (data.vlm_analysis) {
          successMsg += `\n\n**🔍 AI Radiology Report:**\n${data.vlm_analysis}`;
        }
        addMessage("bot", successMsg);
        setShowMediaUpload(false);
        setMediaFile(null);
        setMediaDescription("");
      } else {
        addMessage("bot", `❌ Error: ${data.error}`);
      }
    } catch (error) {
      addMessage("bot", "❌ Σφάλμα κατά το ανέβασμα του media.");
    } finally {
      setIsProcessing(false);
    }
  };

  // =========================================================================
  // SPEECH RECOGNITION
  // =========================================================================
    // =========================================================================
  // SPEECH RECOGNITION
  // =========================================================================
  const startListening = () => {
    if (isListening) return; // μην ξεκινάς δεύτερη φορά αν ήδη ακούς

    const SpeechRecognition =
      window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      alert("Ο browser δεν υποστηρίζει φωνητική αναγνώριση.");
      return;
    }

    const recognition = new SpeechRecognition();
    recognition.lang = "el-GR";
    recognition.interimResults = false;
    recognition.maxAlternatives = 5;

    recognition.onresult = (e) => {
      const speech = pickBestSpeechTranscript(e.results);
      console.log("[SPEECH] onresult:", speech);
      handleSpeech(speech);
      setIsListening(false);
    };

    recognition.onstart = () => {
      console.log("[SPEECH] onstart");
      setIsListening(true);
    };
    recognition.onend = () => {
      console.log("[SPEECH] onend");
      setIsListening(false);
    };

    recognitionRef.current = recognition;
    recognition.start();
  };
    const stopListening = () => {
    const recognition = recognitionRef.current;
    if (recognition) {
      try {
        console.log("[SPEECH] stopListening()");
        recognition.stop();
      } catch (e) {
        console.warn("[SPEECH] Error stopping recognition:", e);
      }
    }
    // Το onend θα καλέσει setIsListening(false) έτσι κι αλλιώς
  };

  // =========================================================================
  // RENDER
  // =========================================================================
  return (
    <div className="flex flex-col h-screen bg-gray-900 text-white">
      {/* CATALOG VIEW — full-page takeover */}
      {appView === 'catalog' && (
        <ScenarioCatalog
          onBack={() => setAppView('simulation')}
          onOpenInEditor={(id) => { setAuthoringScenarioId(id); setAppView('authoring'); }}
        />
      )}
      {/* AUTHORING WORKSPACE VIEW */}
      {appView === 'authoring' && (
        <ScenarioAuthoringWorkspace
          scenarioId={authoringScenarioId || 'workspace_draft'}
          onBack={() => setAppView('catalog')}
        />
      )}
      {/* CONVERSATIONAL AUTHORING VIEW */}
      {appView === 'authoring_chat' && (
        <ConversationalCreator
          onGoToEditor={(id) => { setAuthoringScenarioId(id); setAppView('authoring'); }}
          onBackToCatalog={() => setAppView('catalog')}
        />
      )}
      {appView === 'simulation' && (<>
      {/* HEADER */}
      <header className="p-4 bg-gray-800 shadow-md flex justify-between items-center relative z-10">
        <h1 className="text-xl font-bold flex items-center gap-2">
          MedGraphRAG
        </h1>
        <div className="flex items-center gap-2 bg-gray-900 px-3 py-1.5 rounded-full border border-gray-700">
          <span className={`text-xs font-bold ${isWebSearchEnabled ? 'text-gray-400' : 'text-green-400'}`}>
            {isWebSearchEnabled ? '🌐 Web Search ON' : '🔒 100% Offline (HIPAA)'}
          </span>
          <button 
            onClick={() => setIsWebSearchEnabled(!isWebSearchEnabled)}
            className={`relative inline-flex h-5 w-9 items-center rounded-full transition-colors ${isWebSearchEnabled ? 'bg-blue-500' : 'bg-gray-600'}`}
          >
            <span className={`inline-block h-3 w-3 transform rounded-full bg-white transition-transform ${isWebSearchEnabled ? 'translate-x-5' : 'translate-x-1'}`} />
          </button>
        </div>
        {/* Expert Authoring Button */}
        <div className="flex gap-2">
          <button
            onClick={() => setAppView('authoring_chat')}
            className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded font-semibold text-sm transition-colors"
          >
            Scenario Copilot (Chat)
          </button>
          <button
            onClick={() => setAppView('catalog')}
            className="px-4 py-2 bg-purple-600 hover:bg-purple-700 text-white rounded font-semibold text-sm transition-colors flex items-center gap-2"
          >
            <span>📚</span> Expert Mode
          </button>
        </div>
      </header>

      {/* VITALS MONITOR BAR */}
      {vitals && (
        <div className={`border-b py-2 px-4 shadow-inner flex flex-wrap justify-center gap-6 text-sm md:text-base font-mono transition-all duration-700 ${
          vitals.status === 'ARREST'   ? 'bg-red-950 border-red-700' :
          vitals.status === 'CRITICAL' ? 'bg-red-900 border-red-600 animate-pulse' :
          vitals.status === 'UNSTABLE' ? 'bg-yellow-950 border-yellow-700' :
          'bg-gray-950 border-gray-700'
        }`}>
          {/* Status Badge */}
          {vitals.status && (
            <div className="flex items-center gap-2">
              <span className={`px-2 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider ${
                vitals.status === 'ARREST'   ? 'bg-red-700 text-white animate-ping' :
                vitals.status === 'CRITICAL' ? 'bg-red-600 text-white' :
                vitals.status === 'UNSTABLE' ? 'bg-yellow-600 text-black' :
                'bg-green-700 text-white'
              }`}>{vitals.status}</span>
            </div>
          )}
          {vitals.hr && (
            <div className="flex items-center gap-2">
              <span className="text-red-500 animate-pulse">HR:</span>
              <span className={`font-bold ${parseInt(vitals.hr) > 120 || parseInt(vitals.hr) < 50 ? 'text-red-400' : 'text-green-300'}`}>
                {vitals.hr} <span className="text-xs font-sans text-gray-500">bpm</span>
              </span>
            </div>
          )}
          {vitals.bp && (
            <div className="flex items-center gap-2">
              <span className="text-blue-400">BP:</span>
              <span className={`font-bold ${parseInt(vitals.bp) < 90 ? 'text-red-400' : 'text-blue-300'}`}>
                {vitals.bp} <span className="text-xs font-sans text-gray-500">mmHg</span>
              </span>
            </div>
          )}
          {vitals.spo2 && (
            <div className="flex items-center gap-2">
              <span className="text-cyan-400">SpO2:</span>
              <span className={`font-bold ${parseInt(vitals.spo2) < 90 ? 'text-red-400' : 'text-cyan-300'}`}>
                {vitals.spo2}
              </span>
            </div>
          )}
          {vitals.rr && (
            <div className="flex items-center gap-2 hidden sm:flex">
              <span className="text-gray-400">RR:</span>
              <span className="font-bold text-gray-200">{vitals.rr} <span className="text-xs font-sans text-gray-500">/min</span></span>
            </div>
          )}
          {vitals.temp && (
            <div className="flex items-center gap-2 hidden sm:flex">
              <span className="text-gray-400">Temp:</span>
              <span className={`font-bold ${parseFloat(vitals.temp) > 38.5 ? 'text-orange-400' : 'text-orange-300'}`}>{vitals.temp}</span>
            </div>
          )}
        </div>
      )}

      {/* MAIN CONTENT AREA */}
      <div className="flex-1 flex overflow-hidden">
        {/* CHAT AREA */}
        <main className="flex-1 overflow-y-auto p-4 space-y-4">
        <div className="max-w-4xl mx-auto flex flex-col gap-4">
        {messages.map((m, i) => (
          <div
            key={i}
            className={`p-3 rounded-xl max-w-[80%] whitespace-pre-wrap break-words ${
              m.role === "user"
                ? "bg-blue-600 ml-auto text-right"
                : "bg-gray-700 mr-auto text-left"
            }`}
          >
            {m.text && <ReactMarkdown>{escapeMarkdownLists(m.text)}</ReactMarkdown>}
            {m.question && <div className="mt-4 mb-2 font-bold text-yellow-400">{m.question}</div>}
            {m.options && Object.keys(m.options).length > 0 && (
              <div className="mt-3 flex flex-col gap-2">
                {Object.entries(m.options).map(([key, value]) => (
                  <button
                    key={key}
                    onClick={() => {
                      const choice = `${key}. ${value}`;
                      handleQuestionSend(choice);
                    }}
                    disabled={isProcessing}
                    className="bg-gray-800 hover:bg-gray-600 text-left px-4 py-3 rounded-lg text-sm text-white border border-gray-600 transition-colors shadow-sm"
                  >
                    <span className="font-bold text-blue-400 mr-2">{key}.</span>
                    {value}
                  </button>
                ))}
              </div>
            )}
          </div>
        ))}
        
        {/* STREAMING TEXT */}
        {streamingText && (
          <div className="p-3 rounded-xl max-w-[80%] bg-gray-700 mr-auto text-left">
            <ReactMarkdown>{escapeMarkdownLists(streamingText)}</ReactMarkdown>
            <span className="inline-block w-2 h-4 bg-green-400 animate-pulse ml-1">|</span>
          </div>
        )}
        
        {/* PROCESSING INDICATOR */}
        {isProcessing && !streamingText && (
          <div className="p-3 rounded-xl bg-gray-700 mr-auto flex items-center gap-2">
            <div className="flex gap-1">
              <span className="w-2 h-2 bg-blue-400 rounded-full animate-bounce" style={{animationDelay: '0ms'}}></span>
              <span className="w-2 h-2 bg-blue-400 rounded-full animate-bounce" style={{animationDelay: '150ms'}}></span>
              <span className="w-2 h-2 bg-blue-400 rounded-full animate-bounce" style={{animationDelay: '300ms'}}></span>
            </div>
            <span className="text-gray-400 text-sm">Επεξεργασία...</span>
          </div>
        )}
        
        <div ref={messagesEndRef} />
        </div>
      </main>

      {/* EVIDENCE PANEL (Right Sidebar) */}
      {(showImage || showVideo || showChart || showLabs) && (
        <aside className="w-[400px] bg-gray-800 border-l border-gray-700 flex flex-col overflow-y-auto flex-shrink-0">
          <div className="p-4 bg-gray-900 border-b border-gray-700 flex justify-between items-center sticky top-0 z-10 shadow-md">
            <h2 className="text-lg font-bold flex items-center gap-2">🩺 Clinical Evidence</h2>
            <button 
              onClick={() => { setShowImage(false); setShowVideo(false); setShowChart(false); setShowLabs(false); }}
              className="text-gray-400 hover:text-white bg-gray-800 rounded-full w-8 h-8 flex items-center justify-center transition-colors"
            >
              ✖
            </button>
          </div>
          <div className="p-4 space-y-6">
            {showImage && (
              <div className="bg-gray-900 p-3 rounded-xl border border-gray-700 shadow-lg">
                <div className="flex justify-between items-center mb-2">
                  <h3 className="text-sm font-bold text-gray-300">📷 Imaging</h3>
                  <button onClick={() => setShowImage(false)} className="text-gray-500 hover:text-red-400 text-xs">Close</button>
                </div>
                <img src={imageUrl} alt="Clinical" className="w-full h-auto rounded" />
              </div>
            )}
            {showVideo && (
              <div className="bg-gray-900 p-3 rounded-xl border border-gray-700 shadow-lg">
                <div className="flex justify-between items-center mb-2">
                  <h3 className="text-sm font-bold text-gray-300">🎥 Ultrasound / Video</h3>
                  <button onClick={() => setShowVideo(false)} className="text-gray-500 hover:text-red-400 text-xs">Close</button>
                </div>
                <video src={videoUrl} controls autoPlay loop className="w-full h-auto rounded bg-black" />
              </div>
            )}
            {showChart && (
              <div className="bg-gray-900 p-3 rounded-xl border border-gray-700 shadow-lg">
                <div className="flex justify-between items-center mb-2">
                  <h3 className="text-sm font-bold text-gray-300">
                    {chartData.type === "ecg" ? "❤️ 12-Lead ECG Monitor" : "📊 Chart"}
                  </h3>
                  <button onClick={() => setShowChart(false)} className="text-gray-500 hover:text-red-400 text-xs">Close</button>
                </div>
                <div className={chartData.type === "ecg" ? "ecg-grid rounded p-2" : ""}>
                  <ResponsiveContainer width="100%" height={250}>
                    {Array.isArray(chartData) ? (
                      <BarChart data={chartData}>
                        <XAxis dataKey="Αναθέτουσα Αρχή" tick={{ fontSize: 10 }} interval={0} angle={-45} textAnchor="end" />
                        <YAxis />
                        <Tooltip />
                        <Legend />
                        <Bar dataKey="Πλήθος Αναθέσεων" fill="#3b82f6" />
                      </BarChart>
                    ) : chartData.type === "ecg" ? (
                      <AreaChart data={chartData.points}>
                        <XAxis dataKey="time" hide />
                        <YAxis hide domain={[-0.5, 1.5]} />
                        <Area type="monotone" dataKey="value" stroke="#ff0000" strokeWidth={2} fill="#ff0000" fillOpacity={0.1} isAnimationActive={false} />
                      </AreaChart>
                    ) : (
                      <div className="text-center p-4">No data</div>
                    )}
                  </ResponsiveContainer>
                </div>
              </div>
            )}
            {showLabs && (
              <div className="bg-gray-900 p-3 rounded-xl border border-gray-700 shadow-lg">
                <div className="flex justify-between items-center mb-3 border-b border-gray-800 pb-2">
                  <div>
                    <h3 className="text-sm font-bold text-blue-400">🧪 Laboratory Results</h3>
                    <p className="text-[10px] text-gray-500 uppercase">MedGraphRAG Diagnostic Center</p>
                  </div>
                  <button onClick={() => setShowLabs(false)} className="text-gray-500 hover:text-red-400 text-xs">Close</button>
                </div>
                <div className="overflow-x-auto text-xs">
                  <table className="w-full text-left border-collapse">
                    <thead>
                      <tr className="text-gray-400 border-b border-gray-700">
                        <th className="py-1">Test</th>
                        <th className="py-1 text-right">Result</th>
                        <th className="py-1 text-right">Ref</th>
                      </tr>
                    </thead>
                    <tbody>
                      {labData.map((lab, idx) => (
                        <tr key={idx} className="border-b border-gray-800 hover:bg-gray-800/50">
                          <td className="py-2 text-gray-300">{lab.test}</td>
                          <td className={`py-2 text-right font-bold ${lab.status === "HIGH" ? "text-red-400" : lab.status === "LOW" ? "text-blue-400" : "text-gray-200"}`}>
                            {lab.value} <span className="text-[10px] font-normal text-gray-500">{lab.unit}</span>
                          </td>
                          <td className="py-2 text-right text-gray-500">{lab.ref}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        </aside>
      )}
      </div>

      {/* FOOTER / INPUT */}
      <footer className="p-4 bg-gray-800 border-t border-gray-700">
        <div className="max-w-4xl mx-auto flex flex-col items-end gap-2">
          <div className="flex w-full gap-2">
          <input
            className="flex-1 p-3 rounded-full bg-gray-700 text-white"
            placeholder="Πληκτρολόγησε ερώτηση..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && input.trim() && !isProcessing) {
                handleQuestionSend(input.trim());
              }
            }}
            disabled={isProcessing}
          />
          <button
            onClick={() => setShowTools(!showTools)}
            className="bg-gray-600 px-3 py-2 rounded-full"
          >
            {showTools ? "⬆️" : "⬇️"}
          </button>
        </div>

        {/* TOOLS */}
        {showTools && (
          <div className="flex flex-wrap gap-2 mt-2">
            <button
              onClick={() => input.trim() && handleQuestionSend(input.trim())}
              disabled={isProcessing || !input.trim()}
              className={`px-5 py-2 rounded-full ${
                isProcessing ? "bg-gray-500" : "bg-blue-600 hover:bg-blue-700"
              }`}
            >
              {isProcessing ? "⏳" : "📤"} Αποστολή
            </button>
           <button 
              disabled={isProcessing}
              className={`px-5 py-2 rounded-full ${
                isListening ? "bg-red-600 animate-pulse" : "bg-green-600"
              }`}
            >
              🎤 {isListening ? "Ακούω..." : "Μίλα"}
            </button>

            <button 
              onClick={stopProcessing} 
              className="bg-red-600 px-5 py-2 rounded-full hover:bg-red-700"
            >
              🛑 Σταμάτα
            </button>
            <button 
              onClick={() => setMessages([])} 
              className="bg-yellow-500 px-5 py-2 rounded-full text-black hover:bg-yellow-400"
            >
              🧹 Καθάρισε
            </button>
            <button 
              onClick={() => setShowMediaUpload(true)}
              className="bg-purple-600 px-5 py-2 rounded-full hover:bg-purple-700"
            >
              📁 Ανέβασε Media
            </button>
          </div>
        )}
        </div>
      </footer>

      {/* GRAPH MODAL */}
      {showGraph && (
        <div className="fixed inset-0 bg-black bg-opacity-70 flex items-center justify-center z-50">
          <div className="bg-white text-black p-4 rounded-xl max-w-4xl w-full">
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-bold">🧠 Γράφος</h2>
              <button onClick={() => setShowGraph(false)}>❌</button>
            </div>
            <CytoscapeComponent
              elements={CytoscapeComponent.normalizeElements(graphElements)}
              style={{ width: "100%", height: "400px" }}
              layout={{ name: "cose" }}
            />
          </div>
        </div>
      )}

      {/* MEDIA UPLOAD MODAL */}
      {showMediaUpload && (
        <div className="fixed inset-0 bg-black/80 flex items-center justify-center z-50 p-4">
          <div className="bg-gray-800 text-white p-6 rounded-2xl w-full max-w-lg shadow-2xl border border-gray-700">
            <div className="flex justify-between items-center mb-6">
              <h2 className="text-xl font-bold">📤 Upload Clinical Media</h2>
              <button onClick={() => setShowMediaUpload(false)} className="text-gray-400 hover:text-white">❌</button>
            </div>
            
            <div className="space-y-4">
              <div>
                <label className="block text-sm font-medium mb-1 text-gray-300">Media File (Image/Video)</label>
                <input 
                  type="file" 
                  accept="image/*,video/mp4,video/webm,image/gif"
                  onChange={(e) => setMediaFile(e.target.files[0])}
                  className="w-full p-2 bg-gray-900 rounded border border-gray-600 focus:border-blue-500"
                />
              </div>
              
              <div>
                <label className="block text-sm font-medium mb-1 text-gray-300">Clinical Description / Findings</label>
                <textarea 
                  value={mediaDescription}
                  onChange={(e) => setMediaDescription(e.target.value)}
                  placeholder="e.g. Bedside ultrasound showing severe mitral regurgitation in a 65yo male..."
                  rows="4"
                  className="w-full p-3 bg-gray-900 rounded border border-gray-600 focus:border-blue-500 outline-none resize-none text-white"
                />
                <p className="text-xs text-gray-400 mt-1">This description is used by the AI to retrieve this media during the simulation.</p>
              </div>
              
              <button 
                onClick={handleMediaUploadSubmit}
                disabled={isProcessing || !mediaFile || !mediaDescription.trim()}
                className={`w-full py-3 rounded-xl font-bold transition-colors ${
                  isProcessing || !mediaFile || !mediaDescription.trim() 
                    ? "bg-gray-600 cursor-not-allowed" 
                    : "bg-blue-600 hover:bg-blue-500"
                }`}
              >
                {isProcessing ? "Uploading..." : "Save to Knowledge Base"}
              </button>
            </div>
          </div>
        </div>
      )}



      {/* ── OSCE REPORT CARD MODAL ─────────────────────────────────────── */}
      {showOscReport && oscReport && (
        <div className="fixed inset-0 bg-black/80 backdrop-blur-sm z-50 flex items-center justify-center p-4 overflow-auto">
          <div className="bg-gray-900 border border-gray-700 rounded-2xl shadow-2xl w-full max-w-3xl max-h-[90vh] overflow-y-auto">
            {/* Header */}
            <div className={`p-6 rounded-t-2xl text-center ${oscReport.pass ? 'bg-green-900/60 border-b border-green-700' : 'bg-red-900/60 border-b border-red-700'}`}>
              <h2 className="text-2xl font-bold text-white tracking-tight mb-1">OSCE Report Card</h2>
              <p className="text-gray-300 text-sm">{oscReport.case_summary}</p>
              <div className="mt-4 flex items-center justify-center gap-4">
                <div className="text-center">
                  <div className={`text-5xl font-extrabold ${oscReport.overall_score >= 70 ? 'text-green-400' : oscReport.overall_score >= 50 ? 'text-yellow-400' : 'text-red-400'}`}>
                    {oscReport.overall_score}%
                  </div>
                  <div className="text-gray-400 text-xs uppercase tracking-widest mt-1">Overall Score</div>
                </div>
                <span className={`px-4 py-2 rounded-full font-bold text-sm uppercase tracking-widest ${oscReport.pass ? 'bg-green-600 text-white' : 'bg-red-600 text-white'}`}>
                  {oscReport.pass ? 'PASS' : 'FAIL'}
                </span>
              </div>
            </div>

            {/* Diagnosis Comparison */}
            <div className="p-6 border-b border-gray-700 grid grid-cols-2 gap-4 text-sm">
              <div className="bg-gray-800 rounded-lg p-3">
                <div className="text-gray-400 text-xs uppercase mb-1">Correct Diagnosis</div>
                <div className="text-green-300 font-semibold">{oscReport.final_diagnosis}</div>
              </div>
              <div className="bg-gray-800 rounded-lg p-3">
                <div className="text-gray-400 text-xs uppercase mb-1">Your Diagnosis</div>
                <div className={`font-semibold ${oscReport.student_diagnosis === oscReport.final_diagnosis ? 'text-green-300' : 'text-yellow-300'}`}>
                  {oscReport.student_diagnosis || 'Not stated'}
                </div>
              </div>
            </div>

            {/* Domain Scores */}
            <div className="p-6 border-b border-gray-700 space-y-4">
              <h3 className="text-white font-bold text-sm uppercase tracking-widest mb-3">Domain Scores</h3>
              {oscReport.scores && Object.entries(oscReport.scores).map(([domain, val]) => {
                const score = val?.score ?? 0;
                const feedback = val?.feedback ?? '';
                const label = domain.replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase());
                const color = score >= 70 ? 'bg-green-500' : score >= 50 ? 'bg-yellow-500' : 'bg-red-500';
                return (
                  <div key={domain}>
                    <div className="flex justify-between items-center mb-1">
                      <span className="text-gray-300 text-sm font-medium">{label}</span>
                      <span className={`text-sm font-bold ${score >= 70 ? 'text-green-400' : score >= 50 ? 'text-yellow-400' : 'text-red-400'}`}>{score}%</span>
                    </div>
                    <div className="w-full bg-gray-700 rounded-full h-2 mb-1">
                      <div className={`h-2 rounded-full transition-all duration-700 ${color}`} style={{width: `${score}%`}} />
                    </div>
                    <p className="text-gray-500 text-xs italic">{feedback}</p>
                  </div>
                );
              })}
            </div>

            {/* Patient Outcome */}
            {oscReport.patient_outcome && (
              <div className="p-6 border-b border-gray-700 space-y-4">
                <h3 className="text-white font-bold text-sm uppercase tracking-widest mb-3">Patient Outcome</h3>
                <div className="grid grid-cols-2 gap-4">
                  <div className="bg-gray-800 rounded-lg p-3">
                    <div className="text-gray-400 text-xs uppercase mb-1">Initial Status</div>
                    <div className="text-gray-300 text-sm font-semibold">{oscReport.patient_outcome.initial_status}</div>
                  </div>
                  <div className="bg-gray-800 rounded-lg p-3">
                    <div className="text-gray-400 text-xs uppercase mb-1">Course</div>
                    <div className="text-gray-300 text-sm">{oscReport.patient_outcome.course}</div>
                  </div>
                  <div className="bg-gray-800 rounded-lg p-3">
                    <div className="text-gray-400 text-xs uppercase mb-1">Complications</div>
                    <div className="text-gray-300 text-sm">{oscReport.patient_outcome.complications}</div>
                  </div>
                  <div className="bg-gray-800 rounded-lg p-3">
                    <div className="text-gray-400 text-xs uppercase mb-1">Final Outcome</div>
                    <div className="text-gray-300 text-sm font-semibold">{oscReport.patient_outcome.final_outcome}</div>
                  </div>
                </div>
              </div>
            )}

            {/* Decision Timeline */}
            {oscReport.decision_timeline && oscReport.decision_timeline.length > 0 && (
              <div className="p-6 border-b border-gray-700 space-y-4">
                <h3 className="text-white font-bold text-sm uppercase tracking-widest mb-3">Decision Timeline</h3>
                <div className="space-y-4">
                  {oscReport.decision_timeline.map((step, idx) => (
                    <div key={idx} className="bg-gray-800 p-4 rounded-lg border-l-4" style={{ borderColor: step.correctness === 'Correct' ? '#10B981' : step.correctness === 'Incorrect' ? '#EF4444' : '#F59E0B' }}>
                      <div className="flex items-start justify-between mb-2">
                        <div>
                          <h4 className="text-gray-100 font-bold">{step.correctness === 'Correct' ? '✅' : step.correctness === 'Incorrect' ? '❌' : '⚠️'} {step.node_title}</h4>
                          <span className="text-xs text-gray-500 uppercase tracking-wider">{step.clinical_stage}</span>
                        </div>
                      </div>
                      <div className="text-sm text-gray-300 mb-2">
                        <span className="text-gray-500 mr-2">Selected:</span> 
                        {step.selected_option}
                      </div>
                      <div className="grid grid-cols-2 gap-2 text-xs">
                        <div className="bg-gray-900 p-2 rounded">
                          <span className="text-gray-500 block mb-1 uppercase tracking-wider">Score Impact</span>
                          <span className={step.correctness === 'Incorrect' ? 'text-red-400' : 'text-green-400'}>{step.score_impact}</span>
                        </div>
                        <div className="bg-gray-900 p-2 rounded">
                          <span className="text-gray-500 block mb-1 uppercase tracking-wider">Physiologic Impact</span>
                          <span className="text-gray-400">{step.physiologic_impact}</span>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* Strengths & Improvements */}
            <div className="p-6 grid grid-cols-2 gap-4 border-b border-gray-700">
              <div>
                <h4 className="text-green-400 font-bold text-xs uppercase tracking-widest mb-2">Strengths</h4>
                <ul className="space-y-1">
                  {(oscReport.strengths || []).map((s, i) => (
                    <li key={i} className="text-gray-300 text-sm flex gap-2"><span className="text-green-400">+</span>{s}</li>
                  ))}
                </ul>
              </div>
              <div>
                <h4 className="text-yellow-400 font-bold text-xs uppercase tracking-widest mb-2">Areas for Improvement</h4>
                <ul className="space-y-1">
                  {(oscReport.areas_for_improvement || []).map((a, i) => (
                    <li key={i} className="text-gray-300 text-sm flex gap-2"><span className="text-yellow-400">!</span>{a}</li>
                  ))}
                </ul>
              </div>
            </div>

            {/* Actions */}
            <div className="p-4 flex justify-end gap-3">
              <button onClick={() => window.print()} className="px-4 py-2 bg-gray-700 text-white rounded-lg text-sm hover:bg-gray-600 transition-colors">
                Print Report
              </button>
              <button onClick={() => setShowOscReport(false)} className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm hover:bg-blue-500 transition-colors">
                Close
              </button>
            </div>
          </div>
        </div>
      )}
      </>)}
    </div>
  );
}
