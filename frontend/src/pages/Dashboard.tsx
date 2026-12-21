import { useCallback, useEffect, useMemo, useState } from "react";
import api from "../api/api";
import TransactionForm from "../components/TransactionForm";
import TransactionList from "../components/TransactionList";
import ForecastPanel from "../components/ForecastPanel";
import AnomalyList from "../components/AnomalyList";
import NavBar from "../components/NavBar";
import { summarize } from "../summary";

// Types (Ideally move to a types file)
interface Transaction {
  id: number;
  amount: string;
  transaction_type: "INCOME" | "EXPENSE";
  date: string;
  description: string;
  category_name: string;
  category: number;
}

const Dashboard = () => {
  const [transactions, setTransactions] = useState<Transaction[]>([]);
  const [showAddForm, setShowAddForm] = useState(false);
  // Bumped after every successful fetch so the analytics panels reload with the data.
  const [dataVersion, setDataVersion] = useState(0);

  const summary = useMemo(() => summarize(transactions), [transactions]);

  // Bumping reloadKey refetches the list (after an add, edit or delete).
  const [reloadKey, setReloadKey] = useState(0);
  const fetchTransactions = useCallback(() => setReloadKey((k) => k + 1), []);

  useEffect(() => {
    let active = true; // ignore a response that arrives after a newer request or unmount
    api
      .get<Transaction[]>("transactions/")
      .then((response) => {
        if (!active) return;
        setTransactions(response.data);
        setDataVersion((v) => v + 1);
      })
      .catch((error) => console.error("Error fetching transactions", error));
    return () => {
      active = false;
    };
  }, [reloadKey]);

  return (
    <div className="min-h-screen bg-gray-50 flex flex-col">
      <NavBar />

      <main className="flex-grow max-w-7xl mx-auto py-6 px-4 sm:px-6 lg:px-8 w-full">
        {/* Summary Cards */}
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6 mb-8">
          <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
            <p className="text-sm font-medium text-gray-500">Total Balance</p>
            <p
              className={`text-2xl font-bold mt-2 ${summary.balance >= 0 ? "text-gray-900" : "text-red-600"}`}
            >
              ${summary.balance.toFixed(2)}
            </p>
          </div>
          <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
            <p className="text-sm font-medium text-gray-500">Total Income</p>
            <p className="text-2xl font-bold mt-2 text-green-600">
              +${summary.income.toFixed(2)}
            </p>
          </div>
          <div className="bg-white p-6 rounded-xl shadow-sm border border-gray-100">
            <p className="text-sm font-medium text-gray-500">Total Expenses</p>
            <p className="text-2xl font-bold mt-2 text-red-600">
              -${summary.expense.toFixed(2)}
            </p>
          </div>
        </div>

        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mb-8">
          <div className="lg:col-span-2">
            <ForecastPanel refreshKey={dataVersion} />
          </div>
          <AnomalyList refreshKey={dataVersion} />
        </div>

        <div className="flex justify-between items-center mb-6">
          <h2 className="text-xl font-bold text-gray-800">Transactions</h2>
          <button
            onClick={() => setShowAddForm(!showAddForm)}
            className="bg-indigo-600 text-white px-4 py-2 rounded-md hover:bg-indigo-700 transition"
          >
            {showAddForm ? "Close Form" : "Add Transaction"}
          </button>
        </div>

        {showAddForm && (
          <TransactionForm
            onTransactionAdded={() => {
              fetchTransactions();
              setShowAddForm(false);
            }}
            onCancel={() => setShowAddForm(false)}
          />
        )}

        <TransactionList
          transactions={transactions}
          onTransactionUpdated={fetchTransactions}
        />
      </main>
    </div>
  );
};

export default Dashboard;
