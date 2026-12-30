import qrcode from "qrcode-generator";
import { type ReactNode, useMemo } from "react";
import { Guilloche } from "./Guilloche";

interface Props {
  paper?: string;
  seed: string;
  children: ReactNode;
  stub: ReactNode;
  torn?: boolean;
  className?: string;
  stubClass?: string;
}

/** Two pieces of ticket paper with a perforation between them. */
export function Ticket({ paper = "bg-pink", seed, children, stub, torn, className = "", stubClass = "md:w-56" }: Props) {
  return (
    <div className={`ticket ${torn ? "ticket-torn" : ""} ${className}`}>
      <div className={`ticket-main overflow-hidden ${paper}`}>
        <Guilloche seed={seed} className="-bottom-24 -right-16 w-80 opacity-20" />
        <div className="relative">{children}</div>
      </div>
      <div className={`ticket-stub ${paper} ${stubClass}`}>{stub}</div>
    </div>
  );
}

export function QrCode({ text, className = "" }: { text: string; className?: string }) {
  const { path, size } = useMemo(() => {
    const code = qrcode(0, "M");
    code.addData(text);
    code.make();
    const count = code.getModuleCount();
    let d = "";
    for (let row = 0; row < count; row++) for (let col = 0; col < count; col++) if (code.isDark(row, col)) d += `M${col} ${row}h1v1h-1z`;
    return { path: d, size: count };
  }, [text]);
  return (
    <svg viewBox={`-2 -2 ${size + 4} ${size + 4}`} role="img" aria-label={`QR code of ${text}`} className={`bg-white ${className}`}>
      <path d={path} fill="#2b0a1a" shapeRendering="crispEdges" />
    </svg>
  );
}
