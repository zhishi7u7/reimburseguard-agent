import {useEffect, useState} from "react";

export function useTypewriter(text: string, delay = 18) {
  const [visible, setVisible] = useState("");

  useEffect(() => {
    setVisible("");
    if (!text) return;
    let index = 0;
    const timer = window.setInterval(() => {
      index += 1;
      setVisible(text.slice(0, index));
      if (index >= text.length) window.clearInterval(timer);
    }, delay);
    return () => window.clearInterval(timer);
  }, [text, delay]);

  return visible;
}
