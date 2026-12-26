import "./globals.css";
import { fonts } from "./fonts";

/** The frame of the demo site. Without accounts, so without the sign-in of the app. */
export default function DemoLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${fonts} h-full antialiased`}>
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
