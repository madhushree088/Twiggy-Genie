export function GenieMascot({ className = '', title }) {
  return <svg
    className={`genie-mascot ${className}`.trim()}
    viewBox="0 0 280 300"
    fill="none"
    role={title ? 'img' : undefined}
    aria-label={title}
    aria-hidden={title ? undefined : true}
    xmlns="http://www.w3.org/2000/svg"
  >
    <defs>
      <linearGradient id="genie-shell" x1="42" y1="38" x2="228" y2="276" gradientUnits="userSpaceOnUse">
        <stop stopColor="#fff" />
        <stop offset=".55" stopColor="#e6ddff" />
        <stop offset="1" stopColor="#b8a4f0" />
      </linearGradient>
      <linearGradient id="genie-violet" x1="48" y1="70" x2="227" y2="221" gradientUnits="userSpaceOnUse">
        <stop stopColor="#a98bf2" />
        <stop offset="1" stopColor="#6542bd" />
      </linearGradient>
      <linearGradient id="genie-face" x1="82" y1="88" x2="199" y2="190" gradientUnits="userSpaceOnUse">
        <stop stopColor="#33225a" />
        <stop offset="1" stopColor="#110e28" />
      </linearGradient>
      <linearGradient id="genie-cyan" x1="100" y1="125" x2="187" y2="154" gradientUnits="userSpaceOnUse">
        <stop stopColor="#8cf8ed" />
        <stop offset="1" stopColor="#44d8e8" />
      </linearGradient>
      <filter id="genie-shadow" x="18" y="16" width="244" height="278" colorInterpolationFilters="sRGB" filterUnits="userSpaceOnUse">
        <feGaussianBlur stdDeviation="8" />
      </filter>
    </defs>

    <ellipse cx="140" cy="272" rx="82" ry="13" fill="#4f328b" fillOpacity=".13" filter="url(#genie-shadow)" />

    <path d="M99 222 91 261c-1 7 4 12 11 12h16c6 0 10-4 11-10l6-35m24-6 8 39c1 7 6 11 12 11h15c7 0 11-6 9-13l-11-39" fill="url(#genie-shell)" stroke="#9a83d7" strokeWidth="4" />
    <path d="M91 256h38m37 0h39" stroke="#a38bdf" strokeLinecap="round" strokeWidth="5" />

    <path d="M83 190c-16-3-28 5-31 18l-8 31c-2 8 3 15 11 17 8 2 15-2 17-10l9-25m117-31c16-3 28 5 31 18l8 31c2 8-3 15-11 17-8 2-15-2-17-10l-9-25" fill="url(#genie-shell)" stroke="#9a83d7" strokeWidth="4" />
    <circle cx="55" cy="240" r="11" fill="url(#genie-violet)" />
    <circle cx="225" cy="240" r="11" fill="url(#genie-violet)" />

    <rect x="84" y="184" width="112" height="82" rx="34" fill="url(#genie-shell)" stroke="#9a83d7" strokeWidth="4" />
    <path d="M119 215c7-8 15-12 21-12s14 4 21 12" stroke="#a38bdf" strokeLinecap="round" strokeWidth="4" />
    <circle cx="140" cy="237" r="11" fill="url(#genie-violet)" />
    <circle cx="140" cy="237" r="4" fill="#baf9f0" />

    <path d="M57 116c0-30 24-54 54-54h58c30 0 54 24 54 54v39c0 31-25 56-56 56h-54c-31 0-56-25-56-56v-39Z" fill="url(#genie-violet)" stroke="#6446b7" strokeWidth="5" />
    <rect x="72" y="82" width="136" height="111" rx="42" fill="url(#genie-face)" stroke="#d7caff" strokeWidth="5" />
    <path d="M103 130c4-8 10-12 17-12s13 4 17 12m8 0c4-8 10-12 17-12s13 4 17 12" stroke="url(#genie-cyan)" strokeLinecap="round" strokeWidth="7" />
    <path d="M121 156c6 7 12 10 19 10s13-3 19-10" stroke="url(#genie-cyan)" strokeLinecap="round" strokeWidth="6" />
    <circle cx="53" cy="141" r="19" fill="url(#genie-violet)" stroke="#d8cbff" strokeWidth="5" />
    <circle cx="227" cy="141" r="19" fill="url(#genie-violet)" stroke="#d8cbff" strokeWidth="5" />
    <circle cx="53" cy="141" r="7" fill="#c5fbf4" />
    <circle cx="227" cy="141" r="7" fill="#c5fbf4" />

    <path d="M101 68c-8-7-8-19-1-27 6-6 16-7 23-3 2-12 12-21 25-21 12 0 22 8 25 19 11-3 22 3 24 14 2 7-1 14-6 18" fill="url(#genie-shell)" stroke="#9a83d7" strokeWidth="4" />
    <path d="M104 66h80" stroke="#c1b0ee" strokeLinecap="round" strokeWidth="5" />
    <path d="M140 54v8" stroke="#7c5bc4" strokeLinecap="round" strokeWidth="4" />
    <circle cx="140" cy="49" r="5" fill="#7c5bc4" />
  </svg>;
}
