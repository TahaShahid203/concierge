import { useState } from "react";

import Inbox from "./Inbox";
import Simulator from "./Simulator";

/** The lead's phone and the staff's screen side by side. The phone follows the conversation you open. */
export default function Demo() {
  const [phone, setPhone] = useState<string | undefined>();
  return (
    <div className="grid h-full grid-cols-[24rem_1fr]">
      <div className="min-h-0 border-r border-line"><Simulator embedded phone={phone} /></div>
      <div className="min-h-0"><Inbox compact onSelectPhone={setPhone} /></div>
    </div>
  );
}
