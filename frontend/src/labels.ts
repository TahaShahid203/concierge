/** Plain-language names for handoff reasons, shared by the inbox and the health page. */
export const REASON: Record<string, string> = {
  LEAD_REQUESTED_HUMAN: "Asked for a person", COMPLAINT: "Complaint", PRICE_NEGOTIATION: "Price negotiation", QUESTION_OUTSIDE_SCOPE: "Needs an expert answer",
  ACCESS_PROBLEM: "Access problem", CONTACT_PREFERENCE: "Asked not to be contacted", REPLY_BLOCKED_BY_CHECK: "The assistant wasn't sure how to reply",
  AI_UNAVAILABLE: "The assistant was unavailable", UNSUPPORTED_CONTENT: "Sent images or voice notes", FLOOD_THROTTLED: "Many messages at once", STAFF_TAKEOVER: "Taken over",
};
