interface MessageReceiptProps {
  deliveryState?: "sent" | "delivered" | "seen";
}

export function MessageReceipt({ deliveryState }: MessageReceiptProps) {
  if (!deliveryState) return null;
  const labels = {
    sent: "Sent",
    delivered: "Delivered",
    seen: "Seen",
  };
  return <span className="font-semibold">· {labels[deliveryState]}</span>;
}
