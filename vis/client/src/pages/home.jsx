import React, { useEffect, useRef, useState } from 'react';
import { DotLottieReact } from '@lottiefiles/dotlottie-react';
import './home.css';
import VoiceChatBox from './VoiceChatBox';

const BRIDGE_BASE_URL = 'http://localhost:5055';
const CONVERSATION_HISTORY_URL = `${BRIDGE_BASE_URL}/api/conversation-history`;
const CONVERSATION_STREAM_URL = `${BRIDGE_BASE_URL}/api/conversation-stream`;

const DEFAULT_MESSAGES = [
  {
    id: 'default-assistant-message',
    role: 'assistant',
    text: 'Tap the assistant to begin the voice counselling session. Conversation will appear here in real time.',
  },
];

const FACILITY_VIDEO_SOURCES = [
  '/media/videos/lab1.MP4',
  '/media/videos/lab2.MP4',
  '/media/videos/lab4.MOV',
];

const FACILITY_QUERY_RE = /\b(class\s*rooms?|classrooms?|labs?|laborator(?:y|ies)|campus\s+labs?|classroom\s+facilit(?:y|ies)|lab\s+facilit(?:y|ies)|computer\s+labs?|science\s+labs?|engineering\s+labs?|practical\s+labs?|lab\s+equipment|laboratory\s+equipment|workshops?)\b/i;
function normalizeMessage(message, fallbackKey) {
  const text = message?.text?.trim();
  if (!text) {
    return null;
  }

  const role = message?.role === 'user' ? 'user' : 'assistant';
  return {
    id: message?.id || fallbackKey,
    role,
    text,
  };
}

function mapHistoryToMessages(historyItems) {
  return historyItems
    .map((item, index) => normalizeMessage(item, `history-${index}`))
    .filter(Boolean);
}

function appendUniqueMessage(currentMessages, nextMessage) {
  if (!nextMessage) {
    return currentMessages;
  }

  const alreadyPresent = currentMessages.some((message) => {
    if (message.id && nextMessage.id) {
      return message.id === nextMessage.id;
    }
    return message.role === nextMessage.role && message.text === nextMessage.text;
  });

  if (alreadyPresent) {
    return currentMessages;
  }

  const withoutDefault = currentMessages.filter((message) => message.id !== 'default-assistant-message');
  return [...withoutDefault, nextMessage];
}

// ─────────────────────────── LEFT PANEL ──────────────────────────────────────

function AmenitiesPanel() {
  // Video playlist
  const videoPlaylist = [
    '/media/videos/home.mp4',
    '/media/videos/lab1.MP4',
    '/media/videos/lab2.MP4',
    '/media/videos/lab4.MOV',
  ];
  
  const [currentVideoIndex, setCurrentVideoIndex] = useState(0);
  const videoRef = useRef(null);
  
  // Handle video ended event - play next video
  const handleVideoEnded = () => {
    setCurrentVideoIndex((prevIndex) => (prevIndex + 1) % videoPlaylist.length);
  };
  
  // Update video source when index changes
  useEffect(() => {
    if (videoRef.current) {
      videoRef.current.load();
      videoRef.current.play().catch(err => console.log('Autoplay prevented:', err));
    }
  }, [currentVideoIndex]);
  
  // Block 1: First set of amenities images
  const block1Images = [
    { src: '/media/images/Amenities/1.jpg', caption: 'Amenity 1' },
    { src: '/media/images/Amenities/2.JPG', caption: 'Amenity 2' },
    { src: '/media/images/Amenities/3.JPG', caption: 'Amenity 3' },
    { src: '/media/images/Amenities/4.JPG', caption: 'Amenity 4' },
  ];
  
  // Block 3: Second set of amenities images
  const block3Images = [
    { src: '/media/images/Amenities/5.JPG', caption: 'Amenity 5' },
    { src: '/media/images/Amenities/6.JPG', caption: 'Amenity 6' },
    { src: '/media/images/Amenities/7.JPG', caption: 'Amenity 7' },
    { src: '/media/images/Amenities/8.JPG', caption: 'Amenity 8' },
    { src: '/media/images/Amenities/9.JPG', caption: 'Amenity 9' },
    { src: '/media/images/Amenities/10.JPG', caption: 'Amenity 10' },
    { src: '/media/images/Amenities/11.jpg', caption: 'Amenity 11' },
  ];
  
  // Double for seamless loop
  const doubledBlock1 = [...block1Images, ...block1Images];
  const doubledBlock3 = [...block3Images, ...block3Images];
  
  return (
    <aside className="kiosk-panel kiosk-left">
      <div className="panel-header">
        <span className="panel-header-icon"></span>
        <h2>College Amenities</h2>
      </div>
      
      {/* Block 1: Images - Horizontal Scrolling */}
      <div className="three-block-section">
        <div className="block-scroll-container horizontal">
          <div className="block-scroll-track horizontal" style={{ animationDuration: '20s' }}>
            {doubledBlock1.map((img, i) => (
              <div key={i} className="block-item horizontal">
                <img src={img.src} alt={img.caption} className="block-media horizontal" />
              </div>
            ))}
          </div>
        </div>
      </div>
      
      {/* Block 2: Video Playlist */}
      <div className="three-block-section">
        <div className="video-container">
          <video 
            ref={videoRef}
            className="full-video-player" 
            autoPlay 
            muted 
            playsInline
            controls
            onEnded={handleVideoEnded}
          >
            <source src={videoPlaylist[currentVideoIndex]} type="video/mp4" />
          </video>
        </div>
      </div>
      
      {/* Block 3: Images - Horizontal Scrolling */}
      <div className="three-block-section">
        <div className="block-scroll-container horizontal">
          <div className="block-scroll-track horizontal" style={{ animationDuration: '20s' }}>
            {doubledBlock3.map((img, i) => (
              <div key={i} className="block-item horizontal">
                <img src={img.src} alt={img.caption} className="block-media horizontal" />
              </div>
            ))}
          </div>
        </div>
      </div>
    </aside>
  );
}

// ─────────────────────────── RIGHT PANEL ─────────────────────────────────────

function PlacementTicker() {
  // Video playlist
  const videoPlaylist = [
    '/media/images/placements/videos/1.mp4',
    '/media/images/placements/videos/2.mp4',
    '/media/images/placements/videos/3.mp4',
  ];
  
  const [currentVideoIndex, setCurrentVideoIndex] = useState(0);
  const videoRef = useRef(null);
  
  // Handle video ended event - play next video
  const handleVideoEnded = () => {
    setCurrentVideoIndex((prevIndex) => (prevIndex + 1) % videoPlaylist.length);
  };
  
  // Update video source when index changes
  useEffect(() => {
    if (videoRef.current) {
      videoRef.current.load();
      videoRef.current.play().catch(err => console.log('Autoplay prevented:', err));
    }
  }, [currentVideoIndex]);
  
  // Block 1: First set of placement images
  const block1Images = Array.from({ length: 4 }, (_, i) => ({
    src: `/media/images/placements/CSE/${i + 1}.jpeg`,
    caption: `CSE Placement ${i + 1}`
  }));
  
  // Block 3: Second set of placement images
  const block3Images = Array.from({ length: 7 }, (_, i) => ({
    src: `/media/images/placements/CSE/${i + 5}.jpeg`,
    caption: `CSE Placement ${i + 5}`
  }));
  
  // Double for seamless loop
  const doubledBlock1 = [...block1Images, ...block1Images];
  const doubledBlock3 = [...block3Images, ...block3Images];

  return (
    <aside className="kiosk-panel kiosk-right">
      <div className="panel-header">
        <span className="panel-header-icon"></span>
        <h2>Placements</h2>
      </div>
      
      {/* Block 1: Images - Vertical Scrolling */}
      <div className="three-block-section">
        <div className="block-scroll-container">
          <div className="block-scroll-track" style={{ animationDuration: '20s' }}>
            {doubledBlock1.map((img, i) => (
              <div key={i} className="block-item">
                <img src={img.src} alt={img.caption} className="block-media" />
              </div>
            ))}
          </div>
        </div>
      </div>
      
      {/* Block 2: Video Playlist */}
      <div className="three-block-section">
        <div className="video-container">
          <video 
            ref={videoRef}
            className="full-video-player" 
            autoPlay 
            muted 
            playsInline
            controls
            onEnded={handleVideoEnded}
          >
            <source src={videoPlaylist[currentVideoIndex]} type="video/mp4" />
          </video>
        </div>
      </div>
      
      {/* Block 3: Images - Vertical Scrolling */}
      <div className="three-block-section">
        <div className="block-scroll-container">
          <div className="block-scroll-track" style={{ animationDuration: '20s' }}>
            {doubledBlock3.map((img, i) => (
              <div key={i} className="block-item">
                <img src={img.src} alt={img.caption} className="block-media" />
              </div>
            ))}
          </div>
        </div>
      </div>
    </aside>
  );
}

// ─────────────────────────── MEDIA DISPLAY ───────────────────────────────────

function MediaDisplay({ onAssistantStart, videoMode, activeVideoSrc, onVideoEnd }) {
  const robotClassName = videoMode
    ? 'robot-avatar-container robot-avatar-container-minimized'
    : 'robot-avatar-container';

  const robotAvatarClassName = videoMode
    ? 'robot-avatar robot-avatar-minimized'
    : 'robot-avatar';

  const robotRenderKey = videoMode ? `robot-mini-${activeVideoSrc || 'default'}` : 'robot-full';

  const robotLottieProps = {
    src: 'https://lottie.host/c1110b37-658f-4161-b1e2-9f425e8aefe1/gCOADdinfh.lottie',
    loop: true,
    autoplay: true,
    speed: 1,
    background: 'transparent',
    renderConfig: {
      autoResize: true,
      devicePixelRatio: 2,
      freezeOnOffscreen: false,
    },
    style: {
      width: '100%',
      height: '100%',
      objectFit: 'contain',
      transform: 'translateZ(0)',
      backfaceVisibility: 'hidden',
      imageRendering: 'auto',
    },
  };

  return (
    <div className={`media-display ${videoMode ? 'media-display-video-mode' : ''}`}>
      {videoMode && activeVideoSrc ? (
        <>
          <video
            key={activeVideoSrc}
            className="assistant-topic-video"
            src={activeVideoSrc}
            autoPlay
            muted
            playsInline
            onEnded={onVideoEnd}
            onError={onVideoEnd}
          />
          <div className={robotClassName} role="button" tabIndex={0} onClick={onAssistantStart}>
            <DotLottieReact
              key={robotRenderKey}
              {...robotLottieProps}
              className={robotAvatarClassName}
            />
          </div>
        </>
      ) : (
        <div className={robotClassName} role="button" tabIndex={0} onClick={onAssistantStart}>
          <DotLottieReact
            key={robotRenderKey}
            {...robotLottieProps}
            className={robotAvatarClassName}
          />
        </div>
      )}
    </div>
  );
}

// ─────────────────────────── CLOCK HOOK ──────────────────────────────────────

function useClock() {
  const fmt = () => new Date().toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  const [time, setTime] = useState(fmt);
  useEffect(() => {
    const t = setInterval(() => setTime(fmt()), 1000);
    return () => clearInterval(t);
  }, []);
  return time;
}

// ─────────────────────────── MAIN DASHBOARD ──────────────────────────────────

export default function KioskDashboard() {
  const time = useClock();
  const [messages, setMessages] = useState(DEFAULT_MESSAGES);
  const [assistantRunning, setAssistantRunning] = useState(false);
  const [voiceStatus, setVoiceStatus] = useState('🎤 Listening');
  const [transcriptMode, setTranscriptMode] = useState('Connecting to backend conversation stream');
  const [videoMode, setVideoMode] = useState(false);
  const [activeVideoSrc, setActiveVideoSrc] = useState(null);
  const pendingMessagesRef = useRef([]);
  const pendingVoiceStatusRef = useRef(null);
  const facilityVideoIndexRef = useRef(0);
  const processedFacilityQuestionKeysRef = useRef(new Set());
  const videoModeRef = useRef(false);

  useEffect(() => {
    videoModeRef.current = videoMode;
  }, [videoMode]);

  const clearConversationDisplay = () => {
    pendingMessagesRef.current = [];
    pendingVoiceStatusRef.current = null;
    processedFacilityQuestionKeysRef.current = new Set();
    videoModeRef.current = false;
    setVideoMode(false);
    setActiveVideoSrc(null);
    setMessages([]);
  };

  const flushQueuedConversation = () => {
    if (pendingMessagesRef.current.length) {
      const queuedMessages = pendingMessagesRef.current;
      pendingMessagesRef.current = [];
      setMessages((current) => queuedMessages.reduce((next, message) => appendUniqueMessage(next, message), current));
    }

    if (pendingVoiceStatusRef.current) {
      setVoiceStatus(pendingVoiceStatusRef.current);
      pendingVoiceStatusRef.current = null;
    }
  };

  const startFacilityVideo = () => {
    if (videoModeRef.current) {
      return;
    }

    const nextVideoSrc = FACILITY_VIDEO_SOURCES[facilityVideoIndexRef.current % FACILITY_VIDEO_SOURCES.length];
    facilityVideoIndexRef.current += 1;
    videoModeRef.current = true;
    setVideoMode(true);
    setActiveVideoSrc(nextVideoSrc);
    setVoiceStatus('Facility video playing');
    setTranscriptMode('Showing classroom and lab facilities');
  };

  const handleFacilityVideoEnd = () => {
    videoModeRef.current = false;
    setVideoMode(false);
    setActiveVideoSrc(null);
    setTranscriptMode('Connected to backend conversation stream');
    flushQueuedConversation();
  };

  useEffect(() => {
    let isMounted = true;

    const pollBridgeStatus = async () => {
      try {
        const response = await fetch(`${BRIDGE_BASE_URL}/status`);
        if (!response.ok) {
          throw new Error(`Status check failed: ${response.status}`);
        }

        const status = await response.json();
        if (!isMounted) {
          return;
        }

        const running = Boolean(status.assistantRunning);
        setAssistantRunning(running);
        setVoiceStatus((current) => (running ? current : '🎤 Standby'));
      } catch {
        if (!isMounted) {
          return;
        }

        setAssistantRunning(false);
        setVoiceStatus('🎤 Standby');
      }
    };

    pollBridgeStatus();
    const intervalId = window.setInterval(pollBridgeStatus, 2500);

    return () => {
      isMounted = false;
      window.clearInterval(intervalId);
    };
  }, []);

  useEffect(() => {
    let isMounted = true;

    const loadConversationHistory = async () => {
      try {
        const response = await fetch(CONVERSATION_HISTORY_URL);
        if (!response.ok) {
          throw new Error(`History check failed: ${response.status}`);
        }

        const payload = await response.json();
        if (!isMounted) {
          return;
        }

        const history = Array.isArray(payload?.messages) ? payload.messages : [];
        const nextMessages = mapHistoryToMessages(history);
        setMessages(nextMessages.length ? nextMessages : DEFAULT_MESSAGES);
        setVoiceStatus(payload?.voiceStatus || '🎤 Listening');
        setTranscriptMode('Connected to backend conversation stream');
      } catch {
        if (!isMounted) {
          return;
        }

        setTranscriptMode('Conversation stream unavailable');
      }
    };

    loadConversationHistory();

    return () => {
      isMounted = false;
    };
  }, []);

  useEffect(() => {
    const eventSource = new EventSource(CONVERSATION_STREAM_URL);

    eventSource.onopen = () => {
      setTranscriptMode('Connected to backend conversation stream');
    };

    eventSource.onmessage = (event) => {
      if (!event.data || event.data.startsWith(':')) {
        return;
      }

      try {
        const payload = JSON.parse(event.data);
        if (payload?.type === 'message') {
          const nextMessage = normalizeMessage(payload, payload?.timestamp || payload?.id || String(Date.now()));
          if (!nextMessage) {
            return;
          }

          const messageKey = nextMessage.id || `${nextMessage.role}-${nextMessage.text}`;
          const isFacilityQuestion = nextMessage.role === 'user' && FACILITY_QUERY_RE.test(nextMessage.text);

          if (videoModeRef.current && !isFacilityQuestion) {
            pendingMessagesRef.current.push(nextMessage);
          } else {
            setMessages((current) => appendUniqueMessage(current, nextMessage));
          }

          if (isFacilityQuestion && !processedFacilityQuestionKeysRef.current.has(messageKey)) {
            processedFacilityQuestionKeysRef.current.add(messageKey);
            startFacilityVideo();
          }

          return;
        }

        if (payload?.type === 'ui_trigger' && payload?.name === 'facility_video') {
          startFacilityVideo();
          return;
        }

        if (payload?.type === 'status' && payload?.status) {
          if (videoModeRef.current) {
            pendingVoiceStatusRef.current = payload.status;
            return;
          }

          setVoiceStatus(payload.status);
        }
      } catch (error) {
        console.log('Conversation stream parse failed:', error);
      }
    };

    eventSource.onerror = () => {
      setTranscriptMode('Reconnecting to backend conversation stream');
    };

    return () => {
      eventSource.close();
    };
  }, []);

  const handleAssistantStart = () => {
    setAssistantRunning(true);
    setVoiceStatus('🧠 Processing');
    setTranscriptMode('Starting voice session');
    setMessages([]);
  };

  const startAssistant = async () => {
    try {
      await fetch(`${BRIDGE_BASE_URL}/agent/start`, { method: 'POST' });
      handleAssistantStart();
    } catch (err) {
      console.log('Assistant start failed:', err);
    }
  };

  useEffect(() => {
    startAssistant();
  }, []);

  return (
    <div className="kiosk-root">
      <header className="kiosk-header">
        <div className="kiosk-header-left">
          <img src="/media/images/logo.png" alt="Vignan Logo" className="kiosk-logo-icon" />
        </div>

        <div className="kiosk-header-center">
          Vignan's Foundation for Science,Technology & Research
        </div>

        <div className="kiosk-header-right">
          <div className="accreditations-scroll-container" aria-label={`Time ${time}`}>
            <div className="accreditations-scroll-track">
              <img src="/media/images/accrediations.png" alt="Accreditations" className="kiosk-accreditations-icon" />
              <img src="/media/images/accrediations.png" alt="Accreditations" className="kiosk-accreditations-icon" />
              <img src="/media/images/accrediations.png" alt="Accreditations" className="kiosk-accreditations-icon" />
            </div>
          </div>
        </div>
      </header>

      <main className="kiosk-grid">
        <AmenitiesPanel />

        <section className="kiosk-center">
          <MediaDisplay
            onAssistantStart={startAssistant}
            videoMode={videoMode}
            activeVideoSrc={activeVideoSrc}
            onVideoEnd={handleFacilityVideoEnd}
          />
          <VoiceChatBox
            messages={messages}
            voiceStatus={voiceStatus}
            assistantRunning={assistantRunning}
            transcriptMode={transcriptMode}
          />
        </section>

        <PlacementTicker />
      </main>
    </div>
  );
}