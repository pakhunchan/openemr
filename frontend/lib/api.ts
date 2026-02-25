const BASE_URL =
  process.env.NEXT_PUBLIC_API_URL || "https://openemr.pakhunchan.com";

export interface ChatResponse {
  response: string;
  session_id: string;
}

export interface HistoryMessage {
  role: string;
  content: string;
  timestamp?: string;
}

export async function sendMessage(
  patientId: string,
  message: string,
  sessionId?: string
): Promise<ChatResponse> {
  const res = await fetch(`${BASE_URL}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      patient_id: patientId,
      message,
      session_id: sessionId,
    }),
  });
  if (!res.ok) {
    throw new Error(`API error: ${res.status} ${res.statusText}`);
  }
  return res.json();
}

export async function getHistory(
  patientId: string,
  sessionId: string
): Promise<HistoryMessage[]> {
  const params = new URLSearchParams({
    patient_id: patientId,
    session_id: sessionId,
  });
  const res = await fetch(`${BASE_URL}/api/chat/history?${params}`);
  if (!res.ok) {
    throw new Error(`API error: ${res.status} ${res.statusText}`);
  }
  return res.json();
}
