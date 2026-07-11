import React, { useState, useRef, useEffect } from 'react';
import ReactMarkdown from 'react-markdown';

const API_BASE_URL = import.meta.env.VITE_API_URL || "http://localhost:5050";

export default function ConversationalCreator({ onGoToEditor, onBackToCatalog }) {
  const [messages, setMessages] = useState([
    { role: 'bot', text: 'Hi! I am your Scenario Co-Pilot. Tell me what kind of medical scenario you would like to create (e.g., "Create a hypertension scenario for 5th year students").' }
  ]);
  const [input, setInput] = useState('');
  const [isProcessing, setIsProcessing] = useState(false);
  const [isListening, setIsListening] = useState(false);
  const [sessionId] = useState(`sess_${Math.random().toString(36).substr(2, 9)}`);
  const messagesEndRef = useRef(null);
  
  // MediaRecorder refs for voice
  const mediaRecorderRef = useRef(null);
  const audioChunksRef = useRef([]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages]);

  const sendMessage = async (text) => {
    if (!text.trim()) return;
    
    setMessages(prev => [...prev, { role: 'user', text }]);
    setInput('');
    setIsProcessing(true);

    try {
      const res = await fetch(`${API_BASE_URL}/authoring/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: text, session_id: sessionId })
      });
      const data = await res.json();
      
      if (data.error) throw new Error(data.error);
      
      setMessages(prev => [...prev, { role: 'bot', text: data.result }]);
      
      // Auto-transition logic
      if (data.state && data.state.current_state === 'COMPLETED' && data.state.generated_scenario_id) {
         // Could add a specialized button here, but the markdown parser will handle standard links.
      }
    } catch (err) {
      setMessages(prev => [...prev, { role: 'bot', text: `Error: ${err.message}` }]);
    } finally {
      setIsProcessing(false);
    }
  };

  const startListening = async () => {
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      mediaRecorderRef.current = recorder;
      audioChunksRef.current = [];

      recorder.ondataavailable = e => {
        if (e.data.size > 0) audioChunksRef.current.push(e.data);
      };

      recorder.onstop = async () => {
        const audioBlob = new Blob(audioChunksRef.current, { type: 'audio/webm' });
        await sendVoiceMessage(audioBlob);
        stream.getTracks().forEach(t => t.stop());
      };

      recorder.start();
      setIsListening(true);
    } catch (err) {
      alert("Microphone access denied or not available.");
    }
  };

  const stopListening = () => {
    if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
      mediaRecorderRef.current.stop();
      setIsListening(false);
    }
  };

  const sendVoiceMessage = async (audioBlob) => {
    setIsProcessing(true);
    const formData = new FormData();
    formData.append('audio', audioBlob, 'recording.webm');
    formData.append('session_id', sessionId);

    try {
      const res = await fetch(`${API_BASE_URL}/authoring/voice`, {
        method: 'POST',
        body: formData
      });
      const data = await res.json();
      
      if (data.error) throw new Error(data.error);
      
      setMessages(prev => [
        ...prev, 
        { role: 'user', text: `🎙️ ${data.transcript}` },
        { role: 'bot', text: data.result }
      ]);
    } catch (err) {
      setMessages(prev => [...prev, { role: 'bot', text: `Voice Error: ${err.message}` }]);
    } finally {
      setIsProcessing(false);
    }
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100%', backgroundColor: '#f0f2f5' }}>
      <div style={{ padding: '1rem', backgroundColor: '#2c3e50', color: 'white', fontWeight: 'bold', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
        <span>Conversational Scenario Authoring</span>
        <button 
          onClick={onBackToCatalog}
          style={{ padding: '0.5rem 1rem', backgroundColor: '#34495e', color: 'white', border: '1px solid #7f8c8d', borderRadius: '4px', cursor: 'pointer' }}
        >
          Back to Catalog
        </button>
      </div>
      
      <div style={{ flex: 1, overflowY: 'auto', padding: '1rem' }}>
        {messages.map((m, i) => (
          <div key={i} style={{ 
            display: 'flex', 
            justifyContent: m.role === 'user' ? 'flex-end' : 'flex-start',
            marginBottom: '1rem'
          }}>
            <div style={{
              maxWidth: '70%',
              padding: '1rem',
              borderRadius: '8px',
              backgroundColor: m.role === 'user' ? '#e3f2fd' : '#ffffff',
              color: '#000000',
              boxShadow: '0 1px 3px rgba(0,0,0,0.1)'
            }}>
              {m.role === 'bot' ? (
                <div className="markdown-content text-gray-900" style={{ minWidth: 0, overflowWrap: 'break-word', wordWrap: 'break-word', wordBreak: 'break-word' }}>
                  <ReactMarkdown
                  components={{
                    a: ({node, ...props}) => {
                      if (props.href && props.href.startsWith('#/editor/')) {
                        const sid = props.href.split('#/editor/')[1];
                        return (
                          <button 
                            onClick={() => onGoToEditor(sid)}
                            style={{ padding: '0.5rem 1rem', marginTop: '0.5rem', backgroundColor: '#e74c3c', color: 'white', border: 'none', borderRadius: '4px', cursor: 'pointer', fontWeight: 'bold' }}
                          >
                            Open in Graph Editor
                          </button>
                        );
                      }
                      return <a {...props} />;
                    }
                  }}
                >{m.text}</ReactMarkdown>
                </div>
              ) : (
                <span className="text-gray-900" style={{ wordBreak: 'break-word' }}>{m.text}</span>
              )}
            </div>
          </div>
        ))}
        {isProcessing && (
          <div className="text-gray-900" style={{ alignSelf: 'flex-start', margin: '1rem' }}>
            <em>Processing request...</em>
          </div>
        )}
        <div ref={messagesEndRef} />
      </div>

      <div style={{ padding: '1rem', backgroundColor: 'white', borderTop: '1px solid #ccc', display: 'flex', gap: '0.5rem' }}>
        <button 
          onClick={isListening ? stopListening : startListening}
          style={{
            padding: '0.75rem',
            backgroundColor: isListening ? '#e74c3c' : '#bdc3c7',
            color: 'white',
            border: 'none',
            borderRadius: '4px',
            cursor: 'pointer'
          }}
        >
          {isListening ? 'Stop Mic' : '🎙️ Mic'}
        </button>
        <input 
          className="text-gray-900 placeholder-gray-500 bg-white"
          style={{ flex: 1, padding: '0.75rem', border: '1px solid #ccc', borderRadius: '4px' }}
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={e => e.key === 'Enter' && sendMessage(input)}
          placeholder="e.g. Create a 12-step scenario about STEMI..."
          disabled={isProcessing || isListening}
        />
        <button 
          onClick={() => sendMessage(input)}
          style={{
            padding: '0.75rem 1.5rem',
            backgroundColor: '#2ecc71',
            color: 'white',
            border: 'none',
            borderRadius: '4px',
            cursor: 'pointer'
          }}
          disabled={isProcessing || isListening || !input.trim()}
        >
          Send
        </button>
      </div>
    </div>
  );
}
