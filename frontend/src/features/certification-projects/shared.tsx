import { CheckCircle2 } from "lucide-react";
import type { ReactNode } from "react";

export function MutationReceipt({
  children,
  detail = "结果只保存在本机；不会修改原始资料或发送消息。",
}: {
  children: ReactNode;
  detail?: ReactNode;
}) {
  return (
    <div className="inline-receipt" role="status" aria-live="polite">
      <CheckCircle2 size={18} />
      <div><strong>{children}</strong><span>{detail}</span></div>
    </div>
  );
}
