"use client";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import { useState } from "react";

const InterviewForm = dynamic(
  () => import("../../components/interview-form").then((mod) => mod.InterviewForm),
  { ssr: false },
);

export default function InterviewPage() {
  const [client] = useState(() => new QueryClient());
  return (
    <QueryClientProvider client={client}>
      <InterviewForm />
    </QueryClientProvider>
  );
}
