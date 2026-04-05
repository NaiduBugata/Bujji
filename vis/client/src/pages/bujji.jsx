// import React, { useMemo, useRef, useState, useEffect } from 'react';
// import { AnimatePresence, motion } from 'framer-motion';
// import { Canvas, useFrame } from '@react-three/fiber';
// import { Sphere } from '@react-three/drei';
// import { DotLottieReact } from '@lottiefiles/dotlottie-react';

// function FloatingSpheres() {
//   const group = useRef(null);

//   const spheres = useMemo(() => {
//     return Array.from({ length: 15 }).map((_, i) => {
//       const radius = 8 + Math.random() * 12;
//       const theta = (i / 15) * Math.PI * 2;
//       const phi = Math.acos((Math.random() - 0.5) * 2);

//       return {
//         key: i,
//         position: [
//           radius * Math.sin(phi) * Math.cos(theta),
//           radius * Math.sin(phi) * Math.sin(theta),
//           radius * Math.cos(phi)
//         ],
//         primary: i % 3 === 0
//       };
//     });
//   }, []);

//   useFrame((state) => {
//     if (group.current) {
//       group.current.rotation.y = state.clock.getElapsedTime() * 0.05;
//     }
//   });

//   return (
//     <group ref={group}>
//       {spheres.map((s) => (
//         <Sphere key={s.key} args={[0.15, 16, 16]} position={s.position}>
//           <meshStandardMaterial
//             color={s.primary ? '#3b82f6' : '#60a5fa'}
//             emissive={s.primary ? '#2563eb' : '#3b82f6'}
//             emissiveIntensity={0.4}
//             transparent
//             opacity={0.7}
//           />
//         </Sphere>
//       ))}
//     </group>
//   );
// }

// function BackgroundScene() {
//   return (
//     <Canvas
//       camera={{ position: [0, 0, 12], fov: 50 }}
//       style={{ position: 'absolute', inset: 0 }}
//       dpr={[1, 1.5]}
//       gl={{ antialias: false, alpha: true, powerPreference: 'high-performance' }}
//     >
//       <ambientLight intensity={0.2} />
//       <pointLight position={[15, 15, 15]} intensity={0.8} color="#3b82f6" />
//       <pointLight position={[-15, -15, -15]} intensity={0.4} color="#60a5fa" />
//       <FloatingSpheres />
//     </Canvas>
//   );
// }

// export default function IntroAnimation({ onComplete }) {
//   const [showIntro, setShowIntro] = useState(true);
//   const [isExiting, setIsExiting] = useState(false);
//   const [isMobile, setIsMobile] = useState(false);

//   const welcomeTexts = {
//     en: 'Welcome to Vignan University',
//     te: 'విజ్ఞాన్ విశ్వవిద్యాలయానికి స్వాగతం',
//     hi: 'विग्नान विश्वविद्यालय में आपका स्वागत है'
//   };

//   // Handle responsive layout
//   useEffect(() => {
//     const checkMobile = () => {
//       setIsMobile(window.innerWidth <= 768);
//     };
    
//     checkMobile();
//     window.addEventListener('resize', checkMobile);
    
//     return () => window.removeEventListener('resize', checkMobile);
//   }, []);

//   const handleDismissIntro = () => {
//     if (isExiting) return;

//     // Navigate to home page
//     setIsExiting(true);
//     setTimeout(() => {
//       setShowIntro(false);
//       onComplete?.();
//     }, 700);
//   };

//   return (
//     <AnimatePresence>
//       {showIntro && (
//         <motion.div
//           initial={{ opacity: 1 }}
//           animate={{ opacity: isExiting ? 0 : 1 }}
//           exit={{ opacity: 0 }}
//           transition={{ duration: 0.7 }}
//           onClick={handleDismissIntro}
//           style={{
//             position: 'fixed',
//             top: 0,
//             left: 0,
//             right: 0,
//             bottom: 0,
//             width: '100vw',
//             height: '100vh',
//             zIndex: 99999,
//             background:
//               'linear-gradient(135deg, #0f172a 0%, #1e293b 50%, #0f172a 100%)',
//             overflow: 'hidden',
//             display: 'flex',
//             alignItems: 'center',
//             justifyContent: 'center',
//             cursor: 'pointer'
//           }}
//         >
//           <div style={{ position: 'absolute', width: '100%', height: '100%', opacity: 0.3 }}>
//             <BackgroundScene />
//           </div>

//           <div
//             style={{
//               position: 'absolute',
//               width: '100%',
//               height: '100%',
//               backgroundImage:
//                 'linear-gradient(rgba(59, 130, 246, 0.03) 1px, transparent 1px), linear-gradient(90deg, rgba(59, 130, 246, 0.03) 1px, transparent 1px)',
//               backgroundSize: '50px 50px',
//               opacity: 0.4
//             }}
//           />

//           <div
//             style={{
//               position: 'relative',
//               zIndex: 10,
//               display: 'flex',
//               flexDirection: !isMobile ? 'row' : 'column',
//               alignItems: 'center',
//               justifyContent: 'center',
//               width: '100%',
//               maxWidth: '1400px',
//               padding: '40px',
//               gap: '60px'
//             }}
//           >
//             {/* Left Section - 60% - Text Content */}
//             <div
//               style={{
//                 flex: !isMobile ? '0.6' : '1',
//                 display: 'flex',
//                 flexDirection: 'column',
//                 alignItems: !isMobile ? 'flex-start' : 'center',
//                 justifyContent: 'center',
//                 textAlign: !isMobile ? 'left' : 'center',
//                 width: '100%'
//               }}
//             >
//               <motion.div
//                 initial={{ opacity: 0, y: 30 }}
//                 animate={{ opacity: 1, y: 0 }}
//                 transition={{ duration: 0.8, delay: 0.3 }}
//                 style={{ marginBottom: '30px' }}
//               >
//                 <motion.h1
//                   style={{
//                     fontSize: 'clamp(2.5rem, 8vw, 6rem)',
//                     fontWeight: '700',
//                     background: 'linear-gradient(135deg, #ffffff 0%, #cbd5e1 100%)',
//                     WebkitBackgroundClip: 'text',
//                     WebkitTextFillColor: 'transparent',
//                     backgroundClip: 'text',
//                     letterSpacing: '0.05em',
//                     marginBottom: '16px',
//                     lineHeight: '1.1',
//                     textTransform: 'uppercase'
//                   }}
//                   animate={{ opacity: [1, 0.95, 1] }}
//                   transition={{ duration: 3, repeat: Infinity, ease: 'easeInOut' }}
//                 >
//                   VIGNAN
//                 </motion.h1>

//                 <motion.h2
//                   initial={{ opacity: 0, y: 20 }}
//                   animate={{ opacity: 1, y: 0 }}
//                   transition={{ duration: 0.8, delay: 0.7 }}
//                   style={{
//                     fontSize: 'clamp(1.2rem, 3vw, 2.2rem)',
//                     fontWeight: '300',
//                     color: '#94a3b8',
//                     letterSpacing: '0.3em',
//                     marginBottom: '12px',
//                     textTransform: 'uppercase'
//                   }}
//                 >
//                   COUNSELLING SYSTEM
//                 </motion.h2>
//               </motion.div>

//               <motion.div
//                 initial={{ width: 0, opacity: 0 }}
//                 animate={{ width: '250px', opacity: 1 }}
//                 transition={{ duration: 1, delay: 1.1 }}
//                 style={{
//                   height: '1px',
//                   background: 'linear-gradient(90deg, transparent, #3b82f6, transparent)',
//                   marginBottom: '30px',
//                   position: 'relative',
//                   alignSelf: !isMobile ? 'flex-start' : 'center'
//                 }}
//               >
//                 <div
//                   style={{
//                     position: 'absolute',
//                     left: '50%',
//                     top: '50%',
//                     transform: 'translate(-50%, -50%)',
//                     width: '6px',
//                     height: '6px',
//                     background: '#3b82f6',
//                     borderRadius: '50%',
//                     boxShadow: '0 0 20px rgba(59, 130, 246, 0.8)'
//                   }}
//                 />
//               </motion.div>

//               <motion.p
//                 initial={{ opacity: 0 }}
//                 animate={{ opacity: isExiting ? 0 : 0.8 }}
//                 transition={{ delay: 1.6, duration: 1 }}
//                 style={{
//                   fontSize: 'clamp(0.9rem, 1.8vw, 1.2rem)',
//                   color: '#64748b',
//                   fontWeight: '400',
//                   letterSpacing: '0.1em',
//                   textTransform: 'uppercase',
//                   maxWidth: '600px',
//                   marginBottom: '30px'
//                 }}
//               >
//                 Empowering Excellence Through Guidance
//               </motion.p>

//               {/* User Interaction Prompt */}
//               <motion.div
//                 initial={{ opacity: 0, y: 10 }}
//                 animate={{ opacity: [0.6, 1], y: 0 }}
//                 transition={{ delay: 1.9, duration: 0.6, repeat: Infinity, repeatType: 'reverse' }}
//                 style={{
//                   marginBottom: '30px',
//                   fontSize: '0.9rem',
//                   color: '#60a5fa',
//                   letterSpacing: '0.05em',
//                   textTransform: 'uppercase'
//                 }}
//               >
//                 Click anywhere to continue
//               </motion.div>

//               {/* Multilingual Welcome Section */}
//               <motion.div
//                 initial={{ opacity: 0, y: 20 }}
//                 animate={{ opacity: 1, y: 0 }}
//                 transition={{ delay: 2.2, duration: 0.8 }}
//                 style={{
//                   display: 'flex',
//                   flexDirection: 'column',
//                   gap: '12px',
//                   maxWidth: '700px',
//                   width: '100%'
//                 }}
//               >
//                 <motion.div
//                   style={{
//                     fontSize: 'clamp(1rem, 2vw, 1.4rem)',
//                     fontWeight: '600',
//                     background: 'linear-gradient(90deg, #60a5fa 0%, #3b82f6 50%, #60a5fa 100%)',
//                     WebkitBackgroundClip: 'text',
//                     WebkitTextFillColor: 'transparent',
//                     backgroundClip: 'text',
//                     letterSpacing: '0.03em'
//                   }}
//                 >
//                   {welcomeTexts.en}
//                 </motion.div>

//                 <motion.div
//                   style={{
//                     fontSize: 'clamp(0.95rem, 1.8vw, 1.3rem)',
//                     fontWeight: '500',
//                     background: 'linear-gradient(90deg, #34d399 0%, #10b981 50%, #34d399 100%)',
//                     WebkitBackgroundClip: 'text',
//                     WebkitTextFillColor: 'transparent',
//                     backgroundClip: 'text'
//                   }}
//                 >
//                   {welcomeTexts.te}
//                 </motion.div>

//                 <motion.div
//                   style={{
//                     fontSize: 'clamp(0.95rem, 1.8vw, 1.3rem)',
//                     fontWeight: '500',
//                     background: 'linear-gradient(90deg, #f472b6 0%, #ec4899 50%, #f472b6 100%)',
//                     WebkitBackgroundClip: 'text',
//                     WebkitTextFillColor: 'transparent',
//                     backgroundClip: 'text'
//                   }}
//                 >
//                   {welcomeTexts.hi}
//                 </motion.div>
//               </motion.div>

//               <motion.div style={{ display: 'flex', gap: '12px', marginTop: '40px' }}>
//                 {[0, 1, 2].map((i) => (
//                   <motion.div
//                     key={i}
//                     style={{
//                       width: '8px',
//                       height: '8px',
//                       borderRadius: '50%',
//                       background: '#3b82f6',
//                       boxShadow: '0 0 15px rgba(59, 130, 246, 0.6)'
//                     }}
//                     animate={{ scale: [1, 1.5, 1], opacity: [0.5, 1, 0.5] }}
//                     transition={{
//                       duration: 1.5,
//                       delay: i * 0.2,
//                       repeat: Infinity,
//                       ease: 'easeInOut'
//                     }}
//                   />
//                 ))}
//               </motion.div>
//             </div>

//             {/* Right Section - 40% - Robot Avatar */}
//             <div
//               style={{
//                 flex: !isMobile ? '0.4' : '1',
//                 display: 'flex',
//                 alignItems: 'center',
//                 justifyContent: 'center',
//                 position: 'relative'
//               }}
//             >
//               <motion.div
//                 initial={{ scale: 0, opacity: 0 }}
//                 animate={{ 
//                   scale: 1, 
//                   opacity: 1,
//                   y: [0, -20, 0]
//                 }}
//                 transition={{ 
//                   duration: 0.4, 
//                   delay: 0,
//                   y: {
//                     duration: 3,
//                     repeat: Infinity,
//                     ease: "easeInOut"
//                   }
//                 }}
//                 style={{
//                   width: !isMobile ? '500px' : '320px',
//                   height: !isMobile ? '500px' : '320px',
//                   display: 'flex',
//                   alignItems: 'center',
//                   justifyContent: 'center',
//                   zIndex: 50,
//                   position: 'relative',
//                   transform: 'translateZ(0)',
//                   backfaceVisibility: 'hidden',
//                   willChange: 'transform'
//                 }}
//               >
//                 <DotLottieReact
//                   src="https://lottie.host/c1110b37-658f-4161-b1e2-9f425e8aefe1/gCOADdinfh.lottie"
//                   loop
//                   autoplay
//                   speed={1}
//                   background="transparent"
//                   renderConfig={{
//                     autoResize: true,
//                     devicePixelRatio: 2,
//                     freezeOnOffscreen: false
//                   }}
//                   style={{ 
//                     width: '100%', 
//                     height: '100%',
//                     objectFit: 'contain',
//                     transform: 'translateZ(0)',
//                     backfaceVisibility: 'hidden',
//                     imageRendering: 'auto'
//                   }}
//                 />
//               </motion.div>
//             </div>

//             <div
//               style={{
//                 position: 'absolute',
//                 inset: 0,
//                 overflow: 'hidden',
//                 pointerEvents: 'none'
//               }}
//             >
//               {Array.from({ length: 25 }).map((_, i) => (
//                 <motion.div
//                   key={i}
//                   style={{
//                     position: 'absolute',
//                     width: '2px',
//                     height: '2px',
//                     background: i % 2 === 0 ? '#3b82f6' : '#60a5fa',
//                     borderRadius: '50%',
//                     left: `${Math.random() * 100}%`,
//                     top: `${Math.random() * 100}%`,
//                     filter: 'blur(0.5px)',
//                     opacity: 0.4
//                   }}
//                   animate={{ opacity: [0, 0.6, 0], y: [0, -100], scale: [0, 1, 0] }}
//                   transition={{
//                     duration: 6,
//                     delay: Math.random() * 3,
//                     repeat: Infinity,
//                     ease: 'easeOut'
//                   }}
//                 />
//               ))}
//             </div>

//             <motion.div
//               initial={{ opacity: 0 }}
//               animate={{ opacity: 1 }}
//               transition={{ delay: 2 }}
//               style={{
//                 position: 'absolute',
//                 bottom: '80px',
//                 left: '50%',
//                 transform: 'translateX(-50%)',
//                 width: '300px',
//                 height: '2px',
//                 background: 'rgba(59, 130, 246, 0.1)',
//                 borderRadius: '2px',
//                 overflow: 'hidden'
//               }}
//             >
//               <motion.div
//                 initial={{ width: '0%' }}
//                 animate={{ width: isExiting ? '100%' : '90%' }}
//                 transition={{ duration: 4, ease: 'easeInOut' }}
//                 style={{
//                   height: '100%',
//                   background: 'linear-gradient(90deg, #3b82f6, #60a5fa)',
//                   borderRadius: '2px',
//                   boxShadow: '0 0 10px rgba(59, 130, 246, 0.6)'
//                 }}
//               />
//             </motion.div>
//           </div>
//         </motion.div>
//       )}
//     </AnimatePresence>
//   );
// }
import { motion, AnimatePresence } from "framer-motion";
import { useState, useEffect, useMemo, useCallback, useRef } from "react";
import { DotLottieReact } from "@lottiefiles/dotlottie-react";

/* ══════════════════════════════════════════════
   COLOR TOKENS — Cosmic Indigo / Violet / Teal
   ══════════════════════════════════════════════ */
const C = {
    bg: "#030014",
    deep: "#0a0520",
    violet: "#7c3aed",
    violetDark: "#5b21b6",
    violetLight: "#a78bfa",
    indigo: "#4f46e5",
    teal: "#06b6d4",
    tealLight: "#22d3ee",
    lavender: "#c4b5fd",
    ice: "#e0e7ff",
    white: "#f0f0ff",
    glow: "rgba(124, 58, 237, 0.4)",
    glowTeal: "rgba(6, 182, 212, 0.35)",
    glowSoft: "rgba(167, 139, 250, 0.25)",
};

/* ══════════════════════════════════════════════
   CSS KEYFRAMES (injected once)
   ══════════════════════════════════════════════ */
const STYLE_ID = "intro-cosmic-styles";

function injectStyles() {
    if (document.getElementById(STYLE_ID)) return;
    const style = document.createElement("style");
    style.id = STYLE_ID;
    style.textContent = `
    @keyframes starDrift1 {
      0%   { transform: translateY(0) translateX(0); }
      50%  { transform: translateY(-12px) translateX(6px); }
      100% { transform: translateY(0) translateX(0); }
    }
    @keyframes starDrift2 {
      0%   { transform: translateY(0) translateX(0); }
      50%  { transform: translateY(8px) translateX(-10px); }
      100% { transform: translateY(0) translateX(0); }
    }
    @keyframes starDrift3 {
      0%   { transform: translateY(0) translateX(0); }
      50%  { transform: translateY(-6px) translateX(-8px); }
      100% { transform: translateY(0) translateX(0); }
    }
    @keyframes blobMorph {
      0%   { border-radius: 42% 58% 70% 30% / 45% 45% 55% 55%; transform: rotate(0deg) scale(1); }
      25%  { border-radius: 55% 45% 35% 65% / 58% 42% 58% 42%; transform: rotate(90deg) scale(1.05); }
      50%  { border-radius: 38% 62% 55% 45% / 50% 60% 40% 50%; transform: rotate(180deg) scale(0.97); }
      75%  { border-radius: 62% 38% 42% 58% / 42% 55% 45% 58%; transform: rotate(270deg) scale(1.03); }
      100% { border-radius: 42% 58% 70% 30% / 45% 45% 55% 55%; transform: rotate(360deg) scale(1); }
    }
    @keyframes scanLine {
      0%   { transform: translateY(-100%); }
      100% { transform: translateY(100vh); }
    }
    @keyframes glitchClip1 {
      0%   { clip-path: inset(40% 0 61% 0); transform: translateX(-3px); }
      20%  { clip-path: inset(92% 0 1% 0);  transform: translateX(2px); }
      40%  { clip-path: inset(43% 0 1% 0);  transform: translateX(-1px); }
      60%  { clip-path: inset(25% 0 58% 0); transform: translateX(3px); }
      80%  { clip-path: inset(54% 0 7% 0);  transform: translateX(-2px); }
      100% { clip-path: inset(58% 0 43% 0); transform: translateX(0); }
    }
    @keyframes glitchClip2 {
      0%   { clip-path: inset(65% 0 13% 0); transform: translateX(3px); }
      20%  { clip-path: inset(10% 0 85% 0); transform: translateX(-2px); }
      40%  { clip-path: inset(80% 0 5% 0);  transform: translateX(1px); }
      60%  { clip-path: inset(5% 0 68% 0);  transform: translateX(-3px); }
      80%  { clip-path: inset(45% 0 32% 0); transform: translateX(2px); }
      100% { clip-path: inset(22% 0 55% 0); transform: translateX(0); }
    }
    @keyframes floatParticle {
      0%, 100% { opacity: 0; transform: translateY(0) scale(0.5); }
      10%  { opacity: 1; }
      90%  { opacity: 1; }
      50%  { transform: translateY(-80px) scale(1); }
    }
    @keyframes pulseRing {
      0%   { transform: scale(0); opacity: 0.8; }
      100% { transform: scale(4); opacity: 0; }
    }
  `;
    document.head.appendChild(style);
}

/* ══════════════════════════════════════════════
   3D PARALLAX STARFIELD
   ══════════════════════════════════════════════ */
function Starfield({ mousePos }) {
    const layers = useMemo(() => {
        const makeDots = (count, sizeRange, opacityRange) =>
            Array.from({ length: count }, (_, i) => ({
                id: i,
                x: Math.random() * 100,
                y: Math.random() * 100,
                size: sizeRange[0] + Math.random() * (sizeRange[1] - sizeRange[0]),
                opacity: opacityRange[0] + Math.random() * (opacityRange[1] - opacityRange[0]),
                delay: Math.random() * 5,
            }));
        return [
            { dots: makeDots(80, [0.5, 1.2], [0.3, 0.6]), speed: 0.08, anim: "starDrift1", dur: "18s" },
            { dots: makeDots(50, [1, 2], [0.4, 0.7]), speed: 0.15, anim: "starDrift2", dur: "14s" },
            { dots: makeDots(25, [1.5, 3], [0.5, 0.9]), speed: 0.25, anim: "starDrift3", dur: "10s" },
        ];
    }, []);

    return (
        <>
            {layers.map((layer, li) => (
                <div
                    key={li}
                    style={{
                        position: "absolute",
                        inset: 0,
                        transform: `translate(${mousePos.x * layer.speed}px, ${mousePos.y * layer.speed}px)`,
                        transition: "transform 0.3s ease-out",
                        pointerEvents: "none",
                        animation: `${layer.anim} ${layer.dur} ease-in-out infinite`,
                    }}
                >
                    {layer.dots.map((d) => (
                        <div
                            key={d.id}
                            style={{
                                position: "absolute",
                                left: `${d.x}%`,
                                top: `${d.y}%`,
                                width: d.size,
                                height: d.size,
                                borderRadius: "50%",
                                background: li === 2 ? C.tealLight : li === 1 ? C.violetLight : C.ice,
                                opacity: d.opacity,
                                boxShadow: li === 2 ? `0 0 ${d.size * 3}px ${C.glowTeal}` : "none",
                            }}
                        />
                    ))}
                </div>
            ))}
        </>
    );
}

/* ══════════════════════════════════════════════
   CONSTELLATION WEB (SVG Nodes + Lines)
   ══════════════════════════════════════════════ */
function ConstellationWeb() {
    const nodes = useMemo(
        () => [
            { x: 15, y: 20 }, { x: 35, y: 12 }, { x: 55, y: 22 },
            { x: 75, y: 15 }, { x: 90, y: 28 }, { x: 10, y: 50 },
            { x: 28, y: 42 }, { x: 48, y: 55 }, { x: 68, y: 45 },
            { x: 85, y: 58 }, { x: 20, y: 75 }, { x: 42, y: 80 },
            { x: 60, y: 72 }, { x: 78, y: 82 }, { x: 92, y: 70 },
            { x: 5, y: 35 }, { x: 50, y: 38 }, { x: 95, y: 42 },
        ],
        []
    );

    const edges = useMemo(() => {
        const e = [];
        for (let i = 0; i < nodes.length; i++) {
            for (let j = i + 1; j < nodes.length; j++) {
                const dx = nodes[i].x - nodes[j].x;
                const dy = nodes[i].y - nodes[j].y;
                const dist = Math.sqrt(dx * dx + dy * dy);
                if (dist < 28) {
                    e.push({ from: i, to: j, dist });
                }
            }
        }
        return e;
    }, [nodes]);

    return (
        <svg
            style={{
                position: "absolute",
                inset: 0,
                width: "100%",
                height: "100%",
                pointerEvents: "none",
                opacity: 0.35,
            }}
            viewBox="0 0 100 100"
            preserveAspectRatio="none"
        >
            <defs>
                <linearGradient id="conGrad" x1="0%" y1="0%" x2="100%" y2="100%">
                    <stop offset="0%" stopColor={C.violet} />
                    <stop offset="100%" stopColor={C.teal} />
                </linearGradient>
            </defs>
            {edges.map((edge, i) => (
                <motion.line
                    key={`e-${i}`}
                    x1={nodes[edge.from].x}
                    y1={nodes[edge.from].y}
                    x2={nodes[edge.to].x}
                    y2={nodes[edge.to].y}
                    stroke="url(#conGrad)"
                    strokeWidth="0.15"
                    initial={{ pathLength: 0, opacity: 0 }}
                    animate={{ pathLength: 1, opacity: 0.6 }}
                    transition={{
                        delay: 1.5 + i * 0.08,
                        duration: 1.2,
                        ease: "easeOut",
                    }}
                />
            ))}
            {nodes.map((n, i) => (
                <motion.circle
                    key={`n-${i}`}
                    cx={n.x}
                    cy={n.y}
                    r="0.5"
                    fill={i % 3 === 0 ? C.tealLight : C.violetLight}
                    initial={{ scale: 0, opacity: 0 }}
                    animate={{ scale: [1, 1.5, 1], opacity: [0.5, 1, 0.5] }}
                    transition={{
                        delay: 1.3 + i * 0.06,
                        duration: 3 + (i % 3),
                        repeat: Infinity,
                        ease: "easeInOut",
                    }}
                />
            ))}
        </svg>
    );
}

/* ══════════════════════════════════════════════
   MORPHING BLOB
   ══════════════════════════════════════════════ */
function MorphBlob() {
    return (
        <div
            style={{
                position: "absolute",
                width: "min(500px, 38vw)",
                height: "min(500px, 38vw)",
                minWidth: "280px",
                minHeight: "280px",
                background: `linear-gradient(135deg, ${C.violet}44, ${C.teal}33, ${C.indigo}44)`,
                filter: "blur(60px)",
                animation: "blobMorph 18s ease-in-out infinite",
                pointerEvents: "none",
                zIndex: 0,
            }}
        />
    );
}

/* ══════════════════════════════════════════════
   SCAN LINES OVERLAY
   ══════════════════════════════════════════════ */
function ScanLines() {
    return (
        <div
            style={{
                position: "absolute",
                inset: 0,
                pointerEvents: "none",
                zIndex: 50,
                opacity: 0.04,
                background:
                    "repeating-linear-gradient(0deg, transparent, transparent 2px, rgba(255,255,255,0.03) 2px, rgba(255,255,255,0.03) 4px)",
                mixBlendMode: "overlay",
            }}
        />
    );
}

/* ══════════════════════════════════════════════
   SPOTLIGHT CURSOR
   ══════════════════════════════════════════════ */
function SpotlightCursor({ mousePos }) {
    return (
        <div
            style={{
                position: "absolute",
                left: mousePos.rawX - 200,
                top: mousePos.rawY - 200,
                width: 400,
                height: 400,
                borderRadius: "50%",
                background: `radial-gradient(circle, rgba(124,58,237,0.08) 0%, transparent 70%)`,
                pointerEvents: "none",
                zIndex: 5,
                transition: "left 0.15s ease-out, top 0.15s ease-out",
            }}
        />
    );
}

/* ══════════════════════════════════════════════
   CURTAIN REVEAL (Phase 1)
   ══════════════════════════════════════════════ */
function CurtainReveal({ phase }) {
    return (
        <>
            <motion.div
                initial={{ x: "0%" }}
                animate={{ x: phase >= 1 ? "-100%" : "0%" }}
                transition={{ duration: 1.2, ease: [0.76, 0, 0.24, 1] }}
                style={{
                    position: "absolute",
                    top: 0,
                    left: 0,
                    width: "50%",
                    height: "100%",
                    background: C.bg,
                    zIndex: 100,
                }}
            />
            <motion.div
                initial={{ x: "0%" }}
                animate={{ x: phase >= 1 ? "100%" : "0%" }}
                transition={{ duration: 1.2, ease: [0.76, 0, 0.24, 1] }}
                style={{
                    position: "absolute",
                    top: 0,
                    right: 0,
                    width: "50%",
                    height: "100%",
                    background: C.bg,
                    zIndex: 100,
                }}
            />
        </>
    );
}

/* ══════════════════════════════════════════════
   INITIAL PULSE RING (Phase 0)
   ══════════════════════════════════════════════ */
function PulseRingIntro({ visible }) {
    if (!visible) return null;
    return (
        <div
            style={{
                position: "absolute",
                inset: 0,
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                zIndex: 200,
                pointerEvents: "none",
            }}
        >
            {[0, 0.3, 0.6].map((delay, i) => (
                <div
                    key={i}
                    style={{
                        position: "absolute",
                        width: 80,
                        height: 80,
                        borderRadius: "50%",
                        border: `2px solid ${i === 0 ? C.violet : i === 1 ? C.teal : C.violetLight}`,
                        animation: `pulseRing 1.8s ${delay}s ease-out forwards`,
                    }}
                />
            ))}
            <motion.div
                initial={{ scale: 0, opacity: 0 }}
                animate={{ scale: [0, 1.2, 1], opacity: [0, 1, 0.8] }}
                transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
                style={{
                    width: 12,
                    height: 12,
                    borderRadius: "50%",
                    background: `linear-gradient(135deg, ${C.violet}, ${C.teal})`,
                    boxShadow: `0 0 30px ${C.glow}, 0 0 60px ${C.glowTeal}`,
                }}
            />
        </div>
    );
}

/* ══════════════════════════════════════════════
   FLOATING MOTES (ambient particles)
   ══════════════════════════════════════════════ */
function FloatingMotes({ count = 30 }) {
    const motes = useMemo(
        () =>
            Array.from({ length: count }, (_, i) => ({
                id: i,
                x: Math.random() * 100,
                y: Math.random() * 100,
                size: 2 + Math.random() * 4,
                dur: 4 + Math.random() * 6,
                delay: Math.random() * 8,
                color: Math.random() > 0.5 ? C.violetLight : C.tealLight,
            })),
        [count]
    );

    return (
        <>
            {motes.map((m) => (
                <div
                    key={m.id}
                    style={{
                        position: "absolute",
                        left: `${m.x}%`,
                        top: `${m.y}%`,
                        width: m.size,
                        height: m.size,
                        borderRadius: "50%",
                        background: m.color,
                        opacity: 0,
                        animation: `floatParticle ${m.dur}s ${m.delay}s ease-in-out infinite`,
                        boxShadow: `0 0 ${m.size * 3}px ${m.color}`,
                        pointerEvents: "none",
                    }}
                />
            ))}
        </>
    );
}

/* ══════════════════════════════════════════════
   GLITCH TITLE
   ══════════════════════════════════════════════ */
function GlitchTitle({ text, phase }) {
    const [glitchActive, setGlitchActive] = useState(true);

    useEffect(() => {
        if (phase >= 2) {
            const timer = setTimeout(() => setGlitchActive(false), 1200);
            return () => clearTimeout(timer);
        }
    }, [phase]);

    return (
        <motion.div
            initial={{ opacity: 0, y: 30 }}
            animate={phase >= 2 ? { opacity: 1, y: 0 } : {}}
            transition={{ duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
            style={{ position: "relative", display: "inline-block" }}
        >
            {/* Main text */}
            <h1
                style={{
                    margin: 0,
                    fontSize: "clamp(3rem, 8vw, 7.5rem)",
                    fontFamily: "'Space Grotesk', 'Inter', system-ui, sans-serif",
                    fontWeight: 800,
                    color: "transparent",
                    backgroundImage: `linear-gradient(135deg, ${C.ice} 0%, ${C.lavender} 30%, ${C.violetLight} 60%, ${C.teal} 100%)`,
                    backgroundClip: "text",
                    WebkitBackgroundClip: "text",
                    WebkitTextFillColor: "transparent",
                    lineHeight: 1.05,
                    letterSpacing: "0.08em",
                    filter: `drop-shadow(0 0 40px ${C.glow})`,
                    position: "relative",
                    zIndex: 2,
                }}
            >
                {text}
            </h1>

            {/* Glitch layer 1 - red shift */}
            {glitchActive && phase >= 2 && (
                <h1
                    aria-hidden="true"
                    style={{
                        position: "absolute",
                        top: 0,
                        left: 0,
                        margin: 0,
                        fontSize: "clamp(3rem, 8vw, 7.5rem)",
                        fontFamily: "'Space Grotesk', 'Inter', system-ui, sans-serif",
                        fontWeight: 800,
                        color: "rgba(255, 50, 100, 0.5)",
                        lineHeight: 1.05,
                        letterSpacing: "0.08em",
                        animation: "glitchClip1 0.15s linear infinite",
                        pointerEvents: "none",
                        zIndex: 3,
                    }}
                >
                    {text}
                </h1>
            )}

            {/* Glitch layer 2 - cyan shift */}
            {glitchActive && phase >= 2 && (
                <h1
                    aria-hidden="true"
                    style={{
                        position: "absolute",
                        top: 0,
                        left: 0,
                        margin: 0,
                        fontSize: "clamp(3rem, 8vw, 7.5rem)",
                        fontFamily: "'Space Grotesk', 'Inter', system-ui, sans-serif",
                        fontWeight: 800,
                        color: "rgba(6, 182, 212, 0.5)",
                        lineHeight: 1.05,
                        letterSpacing: "0.08em",
                        animation: "glitchClip2 0.15s linear infinite reverse",
                        pointerEvents: "none",
                        zIndex: 3,
                    }}
                >
                    {text}
                </h1>
            )}
        </motion.div>
    );
}

/* ══════════════════════════════════════════════
   MAGNETIC CTA BUTTON
   ══════════════════════════════════════════════ */
function MagneticButton({ phase, onDismiss }) {
    const ref = useRef(null);
    const [offset, setOffset] = useState({ x: 0, y: 0 });

    const handleMouseMove = useCallback((e) => {
        if (!ref.current) return;
        const rect = ref.current.getBoundingClientRect();
        const cx = rect.left + rect.width / 2;
        const cy = rect.top + rect.height / 2;
        const dx = e.clientX - cx;
        const dy = e.clientY - cy;
        const dist = Math.sqrt(dx * dx + dy * dy);
        const maxDist = 150;
        if (dist < maxDist) {
            const pull = (1 - dist / maxDist) * 0.35;
            setOffset({ x: dx * pull, y: dy * pull });
        } else {
            setOffset({ x: 0, y: 0 });
        }
    }, []);

    const handleMouseLeave = useCallback(() => {
        setOffset({ x: 0, y: 0 });
    }, []);

    useEffect(() => {
        window.addEventListener("mousemove", handleMouseMove);
        return () => window.removeEventListener("mousemove", handleMouseMove);
    }, [handleMouseMove]);

    return (
        <motion.div
            ref={ref}
            initial={{ opacity: 0, y: 20 }}
            animate={phase >= 2 ? { opacity: 1, y: 0 } : {}}
            transition={{ delay: 0.6, duration: 0.8, ease: [0.16, 1, 0.3, 1] }}
            onMouseLeave={handleMouseLeave}
            onClick={(e) => {
                e.stopPropagation();
                onDismiss();
            }}
            whileHover={{ scale: 1.07 }}
            whileTap={{ scale: 0.93 }}
            style={{
                display: "inline-flex",
                alignItems: "center",
                gap: "14px",
                padding: "18px 42px",
                borderRadius: "60px",
                background: `linear-gradient(135deg, ${C.violet}30, ${C.teal}20)`,
                border: `1px solid ${C.violet}55`,
                backdropFilter: "blur(20px)",
                cursor: "pointer",
                position: "relative",
                overflow: "hidden",
                transform: `translate(${offset.x}px, ${offset.y}px)`,
                transition: "transform 0.25s cubic-bezier(0.16, 1, 0.3, 1), box-shadow 0.3s ease",
                boxShadow: `0 0 20px ${C.glow}, 0 8px 32px rgba(0,0,0,0.4)`,
                zIndex: 10,
            }}
        >
            {/* Shimmer sweep */}
            <motion.div
                animate={{ x: ["-120%", "280%"] }}
                transition={{ duration: 2.5, repeat: Infinity, repeatDelay: 4, ease: "easeInOut" }}
                style={{
                    position: "absolute",
                    top: 0,
                    left: 0,
                    width: "30%",
                    height: "100%",
                    background: "linear-gradient(90deg, transparent, rgba(255,255,255,0.08), transparent)",
                    pointerEvents: "none",
                }}
            />
            {/* Pulse ring */}
            <motion.div
                animate={{ scale: [1, 2, 1], opacity: [0.15, 0, 0.15] }}
                transition={{ duration: 3, repeat: Infinity }}
                style={{
                    position: "absolute",
                    inset: -6,
                    borderRadius: "60px",
                    border: `1px solid ${C.violet}33`,
                    pointerEvents: "none",
                }}
            />
            <span
                style={{
                    fontSize: "0.9rem",
                    letterSpacing: "0.2em",
                    textTransform: "uppercase",
                    color: C.lavender,
                    fontWeight: 500,
                    fontFamily: "'Space Grotesk', 'Inter', system-ui, sans-serif",
                    position: "relative",
                    zIndex: 1,
                }}
            >
                Begin Your Journey
            </span>
            <motion.span
                animate={{ x: [0, 8, 0] }}
                transition={{ duration: 1.5, repeat: Infinity, ease: "easeInOut" }}
                style={{
                    color: C.tealLight,
                    fontSize: "1.4rem",
                    position: "relative",
                    zIndex: 1,
                }}
            >
                →
            </motion.span>
        </motion.div>
    );
}

/* ══════════════════════════════════════════════
   GRID OVERLAY (subtle perspective grid)
   ══════════════════════════════════════════════ */
function PerspectiveGrid() {
    return (
        <div
            style={{
                position: "absolute",
                bottom: 0,
                left: 0,
                right: 0,
                height: "45%",
                background: `
                    linear-gradient(to top, ${C.violet}08 1px, transparent 1px),
                    linear-gradient(to right, ${C.violet}08 1px, transparent 1px)
                `,
                backgroundSize: "60px 60px",
                maskImage: "linear-gradient(to top, rgba(0,0,0,0.3) 0%, transparent 80%)",
                WebkitMaskImage: "linear-gradient(to top, rgba(0,0,0,0.3) 0%, transparent 80%)",
                transform: "perspective(500px) rotateX(45deg)",
                transformOrigin: "bottom center",
                pointerEvents: "none",
                opacity: 0.5,
            }}
        />
    );
}

/* ══════════════════════════════════════════════
   ANIMATED GRADIENT BORDER FRAME
   ══════════════════════════════════════════════ */
function BorderFrame({ phase }) {
    return (
        <>
            {/* Top border */}
            <motion.div
                initial={{ scaleX: 0 }}
                animate={phase >= 1 ? { scaleX: 1 } : {}}
                transition={{ delay: 0.3, duration: 1.5, ease: [0.16, 1, 0.3, 1] }}
                style={{
                    position: "absolute",
                    top: 20,
                    left: 20,
                    right: 20,
                    height: 1,
                    background: `linear-gradient(90deg, transparent, ${C.violet}40, ${C.teal}30, transparent)`,
                    transformOrigin: "left",
                    pointerEvents: "none",
                    zIndex: 60,
                }}
            />
            {/* Bottom border */}
            <motion.div
                initial={{ scaleX: 0 }}
                animate={phase >= 1 ? { scaleX: 1 } : {}}
                transition={{ delay: 0.5, duration: 1.5, ease: [0.16, 1, 0.3, 1] }}
                style={{
                    position: "absolute",
                    bottom: 20,
                    left: 20,
                    right: 20,
                    height: 1,
                    background: `linear-gradient(90deg, transparent, ${C.teal}30, ${C.violet}40, transparent)`,
                    transformOrigin: "right",
                    pointerEvents: "none",
                    zIndex: 60,
                }}
            />
            {/* Left border */}
            <motion.div
                initial={{ scaleY: 0 }}
                animate={phase >= 1 ? { scaleY: 1 } : {}}
                transition={{ delay: 0.4, duration: 1.5, ease: [0.16, 1, 0.3, 1] }}
                style={{
                    position: "absolute",
                    left: 20,
                    top: 20,
                    bottom: 20,
                    width: 1,
                    background: `linear-gradient(180deg, transparent, ${C.violet}30, transparent)`,
                    transformOrigin: "top",
                    pointerEvents: "none",
                    zIndex: 60,
                }}
            />
            {/* Right border */}
            <motion.div
                initial={{ scaleY: 0 }}
                animate={phase >= 1 ? { scaleY: 1 } : {}}
                transition={{ delay: 0.6, duration: 1.5, ease: [0.16, 1, 0.3, 1] }}
                style={{
                    position: "absolute",
                    right: 20,
                    top: 20,
                    bottom: 20,
                    width: 1,
                    background: `linear-gradient(180deg, transparent, ${C.teal}30, transparent)`,
                    transformOrigin: "bottom",
                    pointerEvents: "none",
                    zIndex: 60,
                }}
            />
        </>
    );
}

/* ══════════════════════════════════════════════
   CORNER BRACKETS (decorative)
   ══════════════════════════════════════════════ */
function CornerBrackets({ phase }) {
    const corners = [
        { top: 15, left: 15, bT: "top", bL: "left" },
        { top: 15, right: 15, bT: "top", bR: "right" },
        { bottom: 15, left: 15, bB: "bottom", bL: "left" },
        { bottom: 15, right: 15, bB: "bottom", bR: "right" },
    ];

    return (
        <>
            {corners.map((c, i) => (
                <motion.div
                    key={i}
                    initial={{ opacity: 0, scale: 0.5 }}
                    animate={phase >= 1 ? { opacity: 0.4, scale: 1 } : {}}
                    transition={{ delay: 0.8 + i * 0.15, duration: 0.6 }}
                    style={{
                        position: "absolute",
                        ...Object.fromEntries(Object.entries(c).filter(([k]) => ["top", "left", "right", "bottom"].includes(k))),
                        width: 24,
                        height: 24,
                        borderTop: c.bT ? `2px solid ${C.violet}60` : "none",
                        borderBottom: c.bB ? `2px solid ${C.teal}60` : "none",
                        borderLeft: c.bL ? `2px solid ${i < 2 ? C.violet : C.teal}60` : "none",
                        borderRight: c.bR ? `2px solid ${i < 2 ? C.teal : C.violet}60` : "none",
                        pointerEvents: "none",
                        zIndex: 60,
                    }}
                />
            ))}
        </>
    );
}

/* ══════════════════════════════════════════════
   MAIN INTRO COMPONENT
   ══════════════════════════════════════════════ */
export default function IntroAnimation({ onComplete }) {
    const [showIntro, setShowIntro] = useState(true);
    const [isExiting, setIsExiting] = useState(false);
    const [phase, setPhase] = useState(2);
    const [mousePos, setMousePos] = useState({ x: 0, y: 0, rawX: 0, rawY: 0 });

    // Inject CSS keyframes
    useEffect(() => {
        injectStyles();
    }, []);



    // Mouse tracking
    const handleMouseMove = useCallback((e) => {
        setMousePos({
            x: (e.clientX / window.innerWidth - 0.5) * 50,
            y: (e.clientY / window.innerHeight - 0.5) * 50,
            rawX: e.clientX,
            rawY: e.clientY,
        });
    }, []);

    useEffect(() => {
        window.addEventListener("mousemove", handleMouseMove);
        return () => window.removeEventListener("mousemove", handleMouseMove);
    }, [handleMouseMove]);

    const handleDismiss = useCallback(() => {
        if (isExiting) return;
        setIsExiting(true);
        setTimeout(() => {
            setShowIntro(false);
            onComplete?.();
        }, 700);
    }, [isExiting, onComplete]);

    return (
        <AnimatePresence>
            {showIntro && (
                <motion.div
                    onClick={handleDismiss}
                    initial={{ opacity: 0 }}
                    animate={{
                        opacity: isExiting ? 0 : 1,
                        scale: isExiting ? 1.15 : 1,
                        filter: isExiting ? "blur(20px) brightness(1.5)" : "blur(0px) brightness(1)",
                    }}
                    transition={{
                        duration: isExiting ? 1.2 : 0.8,
                        ease: "easeInOut",
                    }}
                    style={{
                        position: "fixed",
                        inset: 0,
                        width: "100vw",
                        height: "100vh",
                        zIndex: 99999,
                        overflow: "hidden",
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "center",
                        cursor: "pointer",
                        background: `
                            radial-gradient(ellipse at 20% 50%, ${C.deep} 0%, transparent 50%),
                            radial-gradient(ellipse at 80% 20%, rgba(79, 70, 229, 0.08) 0%, transparent 50%),
                            radial-gradient(ellipse at 50% 80%, rgba(6, 182, 212, 0.05) 0%, transparent 50%),
                            ${C.bg}
                        `,
                        fontFamily: "'Space Grotesk', 'Inter', system-ui, sans-serif",
                    }}
                >


                    {/* ─── Background Layers ─── */}
                    <Starfield mousePos={mousePos} />
                    <ConstellationWeb />
                    <PerspectiveGrid />
                    <ScanLines />
                    <SpotlightCursor mousePos={mousePos} />
                    <FloatingMotes count={35} />
                    <BorderFrame phase={phase} />
                    <CornerBrackets phase={phase} />

                    {/* ─── Ambient Glow Orbs ─── */}
                    <motion.div
                        animate={{ scale: [1, 1.2, 1], opacity: [0.1, 0.2, 0.1] }}
                        transition={{ duration: 7, repeat: Infinity, ease: "easeInOut" }}
                        style={{
                            position: "absolute",
                            top: "10%",
                            left: "8%",
                            width: 500,
                            height: 500,
                            borderRadius: "50%",
                            background: `radial-gradient(circle, ${C.glow} 0%, transparent 70%)`,
                            filter: "blur(80px)",
                            pointerEvents: "none",
                        }}
                    />
                    <motion.div
                        animate={{ scale: [1, 1.15, 1], opacity: [0.08, 0.18, 0.08] }}
                        transition={{ duration: 9, repeat: Infinity, ease: "easeInOut", delay: 3 }}
                        style={{
                            position: "absolute",
                            bottom: "5%",
                            right: "10%",
                            width: 600,
                            height: 600,
                            borderRadius: "50%",
                            background: `radial-gradient(circle, ${C.glowTeal} 0%, transparent 70%)`,
                            filter: "blur(90px)",
                            pointerEvents: "none",
                        }}
                    />

                    {/* ═══════════════════════════════
                        MAIN CONTENT (side-by-side)
                       ═══════════════════════════════ */}
                    <div
                        style={{
                            position: "relative",
                            zIndex: 10,
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "space-between",
                            width: "100%",
                            maxWidth: "1500px",
                            padding: "40px 5vw",
                            gap: "30px",
                        }}
                    >
                        {/* ══════ LEFT SECTION ══════ */}
                        <div
                            style={{
                                flex: "1 1 48%",
                                display: "flex",
                                flexDirection: "column",
                                justifyContent: "center",
                                alignItems: "center",
                                textAlign: "center",
                                gap: "16px",
                            }}
                        >
                            {/* Title with glitch */}
                            <GlitchTitle text="VIGNAN" phase={phase} />

                            {/* Subtitle */}
                            <motion.h2
                                initial={{ opacity: 0, y: 20 }}
                                animate={phase >= 2 ? { opacity: 1, y: 0 } : {}}
                                transition={{ delay: 0.2, duration: 0.7, ease: [0.16, 1, 0.3, 1] }}
                                style={{
                                    margin: 0,
                                    marginTop: "4px",
                                    fontSize: "clamp(0.7rem, 1.6vw, 1.2rem)",
                                    fontWeight: 300,
                                    color: C.violetLight,
                                    letterSpacing: "0.5em",
                                    textTransform: "uppercase",
                                    fontFamily: "'Space Grotesk', 'Inter', system-ui, sans-serif",
                                }}
                            >
                                Counselling System
                            </motion.h2>

                            {/* CTA */}
                            <div style={{ marginTop: "24px" }}>
                                <MagneticButton phase={phase} onDismiss={handleDismiss} />
                            </div>
                        </div>

                        {/* ──── RIGHT SECTION ──── */}
                        <div
                            style={{
                                flex: "0 0 min(560px, 44vw)",
                                display: "flex",
                                justifyContent: "center",
                                alignItems: "center",
                                position: "relative",
                            }}
                        >
                            {/* Glassy backdrop behind lottie */}
                            <motion.div
                                initial={{ opacity: 0, scale: 0.8 }}
                                animate={{ opacity: 1, scale: 1 }}
                                transition={{ delay: 0.5, duration: 1.2, ease: [0.16, 1, 0.3, 1] }}
                                style={{
                                    position: "absolute",
                                    width: "420px",
                                    height: "420px",
                                    borderRadius: "50%",
                                    background:
                                        "radial-gradient(circle, rgba(59,130,246,0.08) 0%, transparent 70%)",
                                    border: "1px solid rgba(59,130,246,0.08)",
                                }}
                            />

                            <motion.div
                                initial={{ opacity: 0, y: 40 }}
                                animate={{
                                    opacity: 1,
                                    y: [0, -16, 0],
                                }}
                                transition={{
                                    opacity: { delay: 0.4, duration: 1 },
                                    y: { delay: 1.5, duration: 4, repeat: Infinity, ease: "easeInOut" },
                                }}
                                style={{
                                    width: "520px",
                                    height: "520px",
                                    display: "flex",
                                    alignItems: "center",
                                    justifyContent: "center",
                                    filter: "drop-shadow(0 0 40px rgba(59,130,246,0.15))",
                                }}
                            >
                                <DotLottieReact
                                    src="https://lottie.host/c1110b37-658f-4161-b1e2-9f425e8aefe1/gCOADdinfh.lottie"
                                    autoplay
                                    loop
                                />
                            </motion.div>
                        </div>
                    </div>

                    {/* ─── BOTTOM HINT ─── */}
                    <motion.p
                        initial={{ opacity: 0 }}
                        animate={phase >= 2 ? { opacity: [0, 0.3, 0.12, 0.3, 0] } : {}}
                        transition={{ delay: 2, duration: 4, repeat: Infinity, ease: "easeInOut" }}
                        style={{
                            position: "absolute",
                            bottom: 32,
                            fontSize: "0.65rem",
                            letterSpacing: "0.25em",
                            textTransform: "uppercase",
                            color: C.violetLight,
                            pointerEvents: "none",
                            zIndex: 60,
                        }}
                    >
                        Click anywhere to continue
                    </motion.p>

                    {/* ─── BOTTOM DECORATIVE LINE ─── */}
                    <motion.div
                        initial={{ scaleX: 0 }}
                        animate={phase >= 2 ? { scaleX: 1 } : {}}
                        transition={{ delay: 1, duration: 1.5, ease: [0.16, 1, 0.3, 1] }}
                        style={{
                            position: "absolute",
                            bottom: 52,
                            left: "50%",
                            transform: "translateX(-50%)",
                            width: 80,
                            height: 1,
                            background: `linear-gradient(90deg, transparent, ${C.glow}, transparent)`,
                            zIndex: 60,
                        }}
                    />

                    {/* ─── VERSION TAG ─── */}
                    <motion.div
                        initial={{ opacity: 0 }}
                        animate={phase >= 2 ? { opacity: 0.25 } : {}}
                        transition={{ delay: 1.5, duration: 1 }}
                        style={{
                            position: "absolute",
                            top: 28,
                            right: 34,
                            fontSize: "0.55rem",
                            letterSpacing: "0.15em",
                            textTransform: "uppercase",
                            color: C.violetLight,
                            pointerEvents: "none",
                            zIndex: 60,
                        }}
                    >
                        v3.0
                    </motion.div>
                </motion.div>
            )}
        </AnimatePresence>
    );
}