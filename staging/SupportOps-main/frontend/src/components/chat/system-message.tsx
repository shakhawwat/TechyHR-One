interface SystemMessageProps {
  text: string;
}

export function SystemMessage({ text }: SystemMessageProps) {
  return (
    <div className="flex flex-col mx-auto items-center my-4 max-w-[90%]">
      <div className="bg-gray-100 dark:bg-gray-800 text-gray-500 dark:text-gray-400 text-xs px-3 py-1 rounded-full font-medium border border-gray-200 dark:border-gray-700 text-center">
        {text}
      </div>
    </div>
  );
}
