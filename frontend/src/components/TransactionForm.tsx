import React, { useState, useEffect, useRef } from "react";
import api from "../api/api";
import {
  autoSelectCategory,
  formatProbability,
  shouldRequestSuggestions,
  type SuggestionResponse,
} from "../suggestions";
import { localDateString } from "../dates";

interface Category {
  id: number;
  name: string;
}

export interface TransactionData {
  id: number;
  amount: string;
  transaction_type: "INCOME" | "EXPENSE";
  date: string;
  description: string;
  category: number | null;
}

interface TransactionFormProps {
  onTransactionAdded: () => void;
  initialData?: TransactionData;
  onCancel?: () => void;
}

// Wait until the user pauses typing before asking the server.
const SUGGEST_DELAY_MS = 400;

const TransactionForm: React.FC<TransactionFormProps> = ({
  onTransactionAdded,
  initialData,
  onCancel,
}) => {
  const [amount, setAmount] = useState(initialData?.amount || "");
  const [type, setType] = useState(initialData?.transaction_type || "EXPENSE");
  const [description, setDescription] = useState(
    initialData?.description || "",
  );
  const [date, setDate] = useState(
    initialData?.date || localDateString(),
  );
  const [categoryId, setCategoryId] = useState<string>(
    initialData?.category ? String(initialData.category) : "",
  );
  const [categories, setCategories] = useState<Category[]>([]);
  const [newCategory, setNewCategory] = useState("");
  const [isAddingCategory, setIsAddingCategory] = useState(false);

  // Suggestions are stored together with the input they answer, so a reply to an
  // older description is never shown for the current one.
  const [result, setResult] = useState<{
    key: string;
    data: SuggestionResponse;
  } | null>(null);
  // Once the user picks a category themselves, suggestions never overwrite it.
  const userChoseCategory = useRef(Boolean(initialData));

  const isEditing = Boolean(initialData);
  const wantSuggestions = shouldRequestSuggestions(description, isEditing);
  const requestKey = `${type}|${description.trim()}`;
  const current =
    wantSuggestions && result?.key === requestKey ? result.data : null;
  const isSuggesting = wantSuggestions && result?.key !== requestKey;

  useEffect(() => {
    let active = true;
    api
      .get<Category[]>("categories/")
      .then((response) => {
        if (active) setCategories(response.data);
      })
      .catch((error) => console.error("Error fetching categories", error));
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!wantSuggestions) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        const response = await api.post<SuggestionResponse>(
          "transactions/suggest-category/",
          { description: description.trim(), transaction_type: type },
          { signal: controller.signal },
        );
        setResult({ key: requestKey, data: response.data });
        const pick = autoSelectCategory(
          response.data.suggestions,
          userChoseCategory.current,
        );
        if (pick !== null) setCategoryId(String(pick));
      } catch (error) {
        if (!controller.signal.aborted) {
          console.error("Category suggestion failed", error);
        }
      }
    }, SUGGEST_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort(); // a newer keystroke makes this request obsolete
    };
  }, [wantSuggestions, description, type, requestKey]);

  const chooseCategory = (id: string) => {
    userChoseCategory.current = true;
    setCategoryId(id);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const data = {
      amount,
      transaction_type: type,
      description,
      date,
      category: categoryId || null,
    };

    try {
      if (initialData) {
        await api.put(`transactions/${initialData.id}/`, data);
      } else {
        await api.post("transactions/", data);
      }
      onTransactionAdded();
      resetForm();
    } catch (error) {
      console.error("Error saving transaction", error);
    }
  };

  const handleCreateCategory = async () => {
    try {
      const response = await api.post("categories/", { name: newCategory });
      setCategories([...categories, response.data]);
      chooseCategory(String(response.data.id));
      setNewCategory("");
      setIsAddingCategory(false);
    } catch (error) {
      console.error("Error creating category", error);
    }
  };

  const resetForm = () => {
    setAmount("");
    setDescription("");
    setDate(localDateString());
    setCategoryId("");
    userChoseCategory.current = false;
    if (onCancel) onCancel();
  };

  return (
    <div className="bg-white p-6 rounded-lg shadow mb-6">
      <h3 className="text-lg font-bold mb-4">
        {initialData ? "Edit Transaction" : "Add Transaction"}
      </h3>
      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-gray-700 text-sm font-bold mb-2">
              Amount
            </label>
            <input
              type="number"
              step="0.01"
              min="0.01"
              className="w-full px-3 py-2 border border-gray-300 rounded focus:outline-none focus:border-indigo-500"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="block text-gray-700 text-sm font-bold mb-2">
              Type
            </label>
            <select
              className="w-full px-3 py-2 border border-gray-300 rounded focus:outline-none focus:border-indigo-500"
              value={type}
              onChange={(e) =>
                setType(e.target.value as TransactionData["transaction_type"])
              }
            >
              <option value="EXPENSE">Expense</option>
              <option value="INCOME">Income</option>
            </select>
          </div>
        </div>

        <div className="relative">
          <label className="block text-gray-700 text-sm font-bold mb-2">
            Description
          </label>
          <input
            type="text"
            className="w-full px-3 py-2 border border-gray-300 rounded focus:outline-none focus:border-indigo-500"
            placeholder="e.g. Trader Joe's"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
          {isSuggesting && (
            <span className="absolute right-3 top-9 text-xs text-indigo-500 animate-pulse">
              Suggesting…
            </span>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-gray-700 text-sm font-bold mb-2">
              Date
            </label>
            <input
              type="date"
              className="w-full px-3 py-2 border border-gray-300 rounded focus:outline-none focus:border-indigo-500"
              value={date}
              onChange={(e) => setDate(e.target.value)}
              required
            />
          </div>
          <div>
            <label className="block text-gray-700 text-sm font-bold mb-2">
              Category
            </label>
            {isAddingCategory ? (
              <div className="flex gap-2">
                <input
                  type="text"
                  className="w-full px-3 py-2 border border-gray-300 rounded focus:outline-none focus:border-indigo-500"
                  placeholder="New category name"
                  value={newCategory}
                  onChange={(e) => setNewCategory(e.target.value)}
                />
                <button
                  type="button"
                  onClick={handleCreateCategory}
                  className="bg-green-500 text-white px-3 rounded hover:bg-green-600"
                >
                  Save
                </button>
                <button
                  type="button"
                  onClick={() => setIsAddingCategory(false)}
                  className="text-gray-500 hover:text-gray-700"
                >
                  Cancel
                </button>
              </div>
            ) : (
              <div className="flex gap-2">
                <select
                  className="w-full px-3 py-2 border border-gray-300 rounded focus:outline-none focus:border-indigo-500"
                  value={categoryId}
                  onChange={(e) => chooseCategory(e.target.value)}
                >
                  <option value="">Select Category</option>
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  onClick={() => setIsAddingCategory(true)}
                  className="text-indigo-600 text-sm hover:underline whitespace-nowrap"
                >
                  + New
                </button>
              </div>
            )}
          </div>
        </div>

        {current && (
          <div aria-live="polite" data-testid="category-suggestions">
            {current.suggestions.length > 0 ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-sm text-gray-600">Suggested:</span>
                  {current.suggestions.map((s) => {
                    const selected = categoryId === String(s.category);
                    return (
                      <button
                        key={s.category}
                        type="button"
                        onClick={() => chooseCategory(String(s.category))}
                        className={`px-3 py-1 rounded-full text-sm border transition ${
                          selected
                            ? "bg-indigo-600 text-white border-indigo-600"
                            : "bg-white text-indigo-700 border-indigo-200 hover:bg-indigo-50"
                        }`}
                      >
                        {s.category_name}{" "}
                        <span className={selected ? "text-indigo-100" : "text-gray-500"}>
                          {formatProbability(s.probability)}
                        </span>
                      </button>
                    );
                  })}
                </div>
                <p className="text-xs text-gray-400 mt-1">
                  Naive Bayes model trained on your {current.trained_on}{" "}
                  categorised transactions. Correct the category and it learns.
                </p>
              </>
            ) : (
              <p className="text-xs text-gray-400">
                Categorise a few transactions and suggestions will appear here.
              </p>
            )}
          </div>
        )}

        <div className="flex justify-end gap-2">
          {onCancel && (
            <button
              type="button"
              onClick={onCancel}
              className="bg-gray-300 text-gray-700 px-4 py-2 rounded hover:bg-gray-400"
            >
              Cancel
            </button>
          )}
          <button
            type="submit"
            className="bg-indigo-600 text-white px-4 py-2 rounded hover:bg-indigo-700 transition duration-200"
          >
            {initialData ? "Update Transaction" : "Add Transaction"}
          </button>
        </div>
      </form>
    </div>
  );
};

export default TransactionForm;
