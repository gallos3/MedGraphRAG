import { useState, useEffect, useRef } from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts";
import CytoscapeComponent from "react-cytoscapejs";
import ReactMarkdown from "react-markdown";

export default function App() {
  const [messages, setMessages] = useState([]);
  const [input, setInput] = useState("");
  const [userName, setUserName] = useState(localStorage.getItem("userName") || "");
  const [showTools, setShowTools] = useState(false);
  const [showChart, setShowChart] = useState(false);
  const [showGraph, setShowGraph] = useState(false);
  const [chartData, setChartData] = useState([]);
  const [graphElements, setGraphElements] = useState([]);
  const [isListening, setIsListening] = useState(false);
  const [isProcessing, setIsProcessing] = useState(false);
  const recognitionRef = useRef(null);
  const [authority, setAuthority] = useState("");
  const [controlNumber, setControlNumber] = useState("");
  const [inspectors, setInspectors] = useState("");

  const speak = (text) => {
  // Αφαίρεση όλων των emojis (συμβόλων Unicode εκτός βασικών χαρακτήρων)
  const emojiFree = text.replace(/[\p{Emoji_Presentation}\p{Extended_Pictographic}]/gu, "");

  // Ελαφρύ καθάρισμα σημείων στίξης και πολλών κενών
  const cleaned = emojiFree.replace(/\s+/g, " ").trim();
  const utterance = new SpeechSynthesisUtterance(cleaned);
  utterance.lang = "el-GR";
  utterance.pitch = 1.2;
  utterance.rate = 0.9;
  speechSynthesis.speak(utterance);
};

  const addMessage = (role, text) => {
    setMessages((prev) => [...prev, { role, text }]);
  };

  const handleQuestionSend = async (questionText) => {
    const lowered = questionText.toLowerCase().trim();
    if (!questionText.trim()) return;
     setInput("");
    setIsProcessing(true);

    const res = await fetch("http://localhost:5050/ask", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question: questionText })
    });

    const data = await res.json();

    if (data.action === "show_chart") {
      setChartData(data.data || []);
      setShowChart(true);
      if (data.text) addMessage("bot", data.text);
      speak(data.text);
      setIsProcessing(false);
      return;
    }

    if (data.action === "show_graph") {
     console.log("📥 show_graph data received:", data);

      const elements = Array.isArray(data.data) ? data.data : [];
      if (elements.length === 0) {
        addMessage("bot", "⚠️ Δεν υπάρχουν δεδομένα για το γράφημα.");
        setIsProcessing(false);
        return;
      }

      setGraphElements(elements);
      setShowGraph(true);
      if (data.text) addMessage("bot", data.text);
      speak(data.text);
      console.log("📈 Elements set to:", elements);
      setIsProcessing(false);
      return;
    }


    const responseText = data.text || data.result || "⚠️ Δεν δόθηκε απάντηση.";
    addMessage("bot", responseText);
    speak(responseText);
    setIsProcessing(false);

  };

  const stopProcessing = () => {
    speak("Σταμάτησα το ερώτημα.");
    addMessage("bot", "✅ Το ερώτημα ακυρώθηκε.");
    setIsProcessing(false);
  };

  const handleSpeech = (speech) => {
    const normalized = speech.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
      if (normalized.includes("γεια") || normalized.includes("καλημερα") || normalized.includes("καλησπερα")) {
      const now = new Date();
      const hour = now.getHours();
      const greeting = hour < 12 ? "Καλημέρα" : hour < 18 ? "Καλησπέρα" : "Καλησπέρα";
      if (userName) {
        speak(`${greeting} ${userName}! Τι θα ήθελες να δούμε σήμερα;`);
        addMessage("bot", `${greeting} ${userName}!`);
      } else {
        speak(`${greeting}! Πώς σε λένε;`);
        addMessage("bot", `${greeting}! Πώς σε λένε;`);
      }
      return;
    }

    if (normalized.startsWith("με λενε")) {
      const name = speech.toLowerCase().replace(/^με λενε\s*/i, "").replace(/^με λένε\s*/i, "").trim();
      setUserName(name);
      speak(`Χάρηκα πολύ ${name}. Πες μου πώς μπορώ να σε βοηθήσω.`);
      addMessage("bot", `Χάρηκα πολύ ${name}. Πες μου πώς μπορώ να σε βοηθήσω.`);
      return;
    }

    if (normalized.includes("τι ωρα ειναι")) {
      const now = new Date();
      const time = now.toLocaleTimeString("el-GR", { hour: "2-digit", minute: "2-digit" });
      const msg = `Η ώρα είναι ${time}`;
      speak(msg);
      addMessage("bot", msg);
      return;
    }

      if (normalized.includes("τι μπορεις να κανεις")) {
      const response = "Μπορώ να σε βοηθήσω να αναλύσεις τα δεδομένα των δημοσίων συμβάσεων και να σου προτείνω φορείς προς έλεγχο βάσει μεθοδολογίας ανάλυσης κινδύνου.";
      speak(response);
      addMessage("bot", response);
      return;
    }

    if (normalized.includes("ανεκδοτ")) {
      // Ανέκδοτα σε έναν πίνακα
      const jokes = [
          "Γιατί η σύμβαση πήγε στον ψυχολόγο; Είχε προβλήματα με τη δέσμευσή της!",
          "Πώς λέγεται μια σύμβαση που ανήκει στην κοινότητα ΛΟΑΤΚΙ; Τροποποιητική!",
          "Γιατί σε κάποιες χώρες αργεί πολύ η διαδικασία σύναψης μιας σύμβασης; Τους αρέσει το αργό μαγείρεμα!",
          "Γιατί η σύμβαση δεν παντρεύτηκε; Όλοι οι γαμπροί της κάνανε ακατάλληλες προσφορές!",
          "Τι λέει μια σύμβαση που βγήκε στη ζητιανιά; Ότι προαιρείστε!",
          "γιατί μια αναθέτουσα αρχή δεν κάνει συμβάσεις; Δεν μπορεί να κάνει δεσμεύσεις!",
          "Πόσο διαρκεί μια δημόσια σύμβαση; Όσο χρειάζεται για να βρουν τη σωστή προσφορά!"
      ];
  
      // Επιλογή τυχαίου ανέκδοτου από τον πίνακα
      const randomJoke = jokes[Math.floor(Math.random() * jokes.length)];
  
      // Λέει το ανέκδοτο και το εμφανίζει
      speak(randomJoke);
      addMessage("bot", randomJoke);
      return;
  }

    if (normalized.includes("σταματα") || normalized.includes("σταματησε")) {
      speak("Σταμάτησα το ερώτημα. Περιμένω νέα ερώτηση.");
      addMessage("bot", "✅ Το ερώτημα ακυρώθηκε.");
      setIsProcessing(false);
      return;
    }

    if (normalized.includes("καθαρισε")) {
      setMessages([]);
      speak("Καθάρισα την οθόνη.");
      addMessage("bot", "🧹 Η οθόνη καθαρίστηκε.");
      return;
    }
        if (normalized.startsWith("θα σου κανει μια ερωτηση")) {
      const parts = normalized.split("θα σου κανει μια ερωτηση");
      const rawName = parts[1]?.trim().replace(/^ο |^η /i, "").trim();
      const name = rawName.toLowerCase();   
      let response = `Γεια σου ${name}. Τι θα ήθελες να δούμε σήμερα;`;

      if (name.includes("αναπληρώτρια διοικητή")) {
        response = "Ω! Πρέπει να βάλω τα δυνατά μου. Καλησπέρα Αλεξάνδρα, τι θα ήθελες να δούμε;";
      } else if (name.includes("βαρσακελης") || name.includes("καθηγητα")) {
        response = "Πρέπει να βάλω τα δυνατά μου! Καλησπέρα καθηγητά. τι θα θέλατε να δούμε;";
      } else if (name.includes("ζωη")) {
        response = "Βρε το Ζωουλάκι... άντε ρώτα τι θέλεις να μάθεις;";
      } else if (name.includes("λεωνιδας")) {
        response = "Γεια σου Λεωνίδα... Έμαθες python στον μπαμπά σου;";
      } else if (name.includes("ελενη")) {
        response = "Α   ρε Ελενίτσα τι τραβάς... Εσύ ρώτα ότι θες, θα στα πω όλα....";
      }

      speak(response);
      addMessage("bot", response);
      return;
    }

    if (normalized.includes("θα σου κανω ερωτηση εγω")) {
      const message = `Εντάξει ${userName || "ξανά"}. Πες μου τι θέλεις να δούμε.`;
      speak(message);
      addMessage("bot", message);
      return;
    }
  addMessage("user", speech); 
  handleQuestionSend(speech);
  };
  const handleFileUpload = async (e) => {
  const file = e.target.files[0];
  if (!file) return;

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("http://localhost:5050/upload_csv", {
      method: "POST",
      body: formData
    });

    const data = await res.json();

    // ✅ Εδώ είναι τώρα ΟΚ να χρησιμοποιήσεις το data
    if (data.warnings && data.warnings.length > 0) {
      data.warnings.forEach(w => addMessage("bot", `⚠️ ${w}`));
    }

    addMessage("bot", data.message || "✅ Το αρχείο ανέβηκε.");
  } catch (error) {
    addMessage("bot", "❌ Σφάλμα κατά το ανέβασμα του αρχείου.");
    console.error("Upload error:", error);
  }
};
 const downloadDocxReport = async () => {
    const year = "2024";
    if (!authority || !controlNumber || !inspectors) {
      alert("❗ Συμπλήρωσε όλα τα πεδία: Αναθέτουσα αρχή, Αριθμός εντολής, Επιθεωρητές.");
      return;
    }

    try {
      const res = await fetch(`http://localhost:5050/export_docx?authority=${encodeURIComponent(authority)}&year=${year}&audit_order_number=${encodeURIComponent(controlNumber)}&inspectors=${encodeURIComponent(inspectors)}`);
      if (!res.ok) throw new Error("Λάθος στο κατέβασμα του αρχείου");

      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `αναφορά_${authority}_${year}.docx`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      alert("❌ Σφάλμα κατά το κατέβασμα του αρχείου.");
      console.error(err);
    }
  };

  const downloadAllDocxReport = async () => {
    try {
      const res = await fetch("http://localhost:5050/export_summary");
      if (!res.ok) throw new Error("Σφάλμα στο κατέβασμα της συγκεντρωτικής αναφοράς");

      const blob = await res.blob();
      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `συγκεντρωτική_έκθεση.docx`;
      a.click();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      alert("❌ Απέτυχε η λήψη της συγκεντρωτικής αναφοράς.");
      console.error(err);
    }
  };
  const startListening = () => {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) return alert("Ο browser δεν υποστηρίζει φωνητική αναγνώριση.");
    const recognition = new SpeechRecognition();
    recognition.lang = "el-GR";
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onresult = (e) => {
      const speech = e.results[0][0].transcript;
      handleSpeech(speech);
      setIsListening(false);
    };

    recognition.onstart = () => setIsListening(true);
    recognition.onend = () => setIsListening(false);

    recognition.start();
    recognitionRef.current = recognition;
  };

  useEffect(() => {
    let holdTimer;
    const handleMouseDown = (e) => {
      if (e.button === 0) {
        holdTimer = setTimeout(() => startListening(), 500);
      }
    };
    const handleMouseUp = () => clearTimeout(holdTimer);
    window.addEventListener("mousedown", handleMouseDown);
    window.addEventListener("mouseup", handleMouseUp);
    return () => {
      window.removeEventListener("mousedown", handleMouseDown);
      window.removeEventListener("mouseup", handleMouseUp);
    };
  }, []);

  return (
    <div className="min-h-screen bg-gray-900 text-white flex flex-col items-center justify-center p-4">
      <h1 className="text-2xl font-bold mb-4">Simple</h1>

      <div className="w-full max-w-3xl h-[60vh] overflow-y-auto bg-gray-800 rounded-2xl shadow-lg p-4 space-y-2">
        {messages.map((m, i) => (
        <div
          key={i}
          className={`p-3 rounded-xl max-w-[70%] whitespace-pre-wrap break-words ${
            m.role === "user" ? "bg-blue-600 self-end text-right" : "bg-gray-700 self-start text-left"
          }`}
        >
          <ReactMarkdown>{m.text}</ReactMarkdown>
        </div>
      ))}

      </div>

      <div className="w-full max-w-3xl flex flex-col items-end mt-4">
        <div className="flex w-full gap-2">
          <input
            className="flex-1 p-3 rounded-full bg-gray-700 text-white"
            placeholder="Πληκτρολόγησε κάτι..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && input.trim()) {
                addMessage("user", input);
                handleQuestionSend(input.trim());
                setInput("");
              }
            }}
          />

          <button
            onClick={() => setShowTools(!showTools)}
            className="bg-gray-600 px-3 py-2 rounded-full"
          >{showTools ? "⬆️" : "⬇️"}</button>
        </div>

       {showTools && (
  <div className="flex flex-wrap gap-2 mt-2">
    <button
      onClick={() => {
        addMessage("user", input);
        handleQuestionSend(input.trim());
      }}
      className="bg-blue-600 px-5 py-2 rounded-full"
    >
      Αποστολή
    </button>
    <button onClick={startListening} className="bg-green-600 px-5 py-2 rounded-full">🎤 Μίλα</button>
    <button onClick={stopProcessing} className="bg-red-600 px-5 py-2 rounded-full">🛑 Σταμάτα</button>
    <button onClick={() => setMessages([])} className="bg-yellow-500 px-5 py-2 rounded-full text-black">🧹 Καθάρισε</button>
    <button
      onClick={downloadAllDocxReport}
      className="bg-white text-black px-5 py-2 rounded-full"
    >
      📄 Κατέβασε αναφορά
    </button>

      <label className="bg-purple-600 px-5 py-2 rounded-full cursor-pointer">
      📁 Ανέβασε CSV
      <input type="file" accept=".csv" onChange={handleFileUpload} className="hidden" />
    </label>
  </div>
)}
      </div>

      {showChart && (
        <div className="fixed inset-0 bg-black bg-opacity-70 flex items-center justify-center z-50">
          <div className="bg-white text-black p-4 rounded-xl max-w-4xl w-full">
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-bold">📊 Διάγραμμα</h2>
              <button onClick={() => setShowChart(false)}>❌</button>
            </div>
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={chartData}>
                <XAxis dataKey="Αναθέτουσα Αρχή" tick={{ fontSize: 10 }} interval={0} angle={-45} textAnchor="end" />
                <YAxis />
                <Tooltip />
                <Legend />
                <Bar dataKey="Πλήθος Αναθέσεων" fill="#82ca9d" />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      )}

      {showGraph && (
        <div className="fixed inset-0 bg-black bg-opacity-70 flex items-center justify-center z-50">
          <div className="bg-white text-black p-4 rounded-xl max-w-4xl w-full">
            <div className="flex justify-between items-center mb-4">
              <h2 className="text-lg font-bold">🧠 Γράφος</h2>
              <button onClick={() => setShowGraph(false)}>❌</button>
            </div>
            <CytoscapeComponent
              elements={CytoscapeComponent.normalizeElements(graphElements)}
              style={{ width: "100%", height: "400px", backgroundColor: "#f9fafb" }}
              layout={{ name: "cose" }}
              stylesheet={[
                { selector: "node", style: { content: "data(label)", color: "black", backgroundColor: "#4299e1", textValign: "center", textHalign: "center" } },
                { selector: "edge", style: { width: 2, lineColor: "#4b5563", targetArrowColor: "#4b5563", targetArrowShape: "triangle" } }
              ]}
            />
          </div>
        </div>
      )}
    </div>
  );
}
