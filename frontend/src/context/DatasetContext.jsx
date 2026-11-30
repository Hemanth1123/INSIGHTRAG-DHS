import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { useStored } from "./WorkspaceContext.jsx";

const DatasetContext = createContext(null);

export function DatasetProvider({ children }) {
  const [storedDataset, storeDataset] = useStored("de_dataset", null);
  const [datasets, setDatasets] = useStored("insight-datasets", storedDataset ? [storedDataset] : []);
  const [dataset, selectDataset] = useState(storedDataset);
  const [eda, setEda] = useState(null);
  const [summary, setSummary] = useState(null);

  const rememberDataset = useCallback((entry) => {
    const { preview, ...metadata } = entry;
    setDatasets((current) => [metadata, ...current.filter((item) => item.dataset_id !== metadata.dataset_id)].slice(0, 40));
  }, [setDatasets]);

  useEffect(() => {
    if (!dataset) { storeDataset(null); return; }
    const { preview, ...metadata } = dataset;
    storeDataset(metadata);
    rememberDataset(dataset);
  }, [dataset, rememberDataset, storeDataset]);

  const setDataset = useCallback((next) => {
    if (dataset?.dataset_id !== next?.dataset_id) {
      setEda(null);
      setSummary(null);
    }
    selectDataset(next);
  }, [dataset?.dataset_id]);

  const forgetDataset = useCallback((id) => {
    setDatasets((current) => current.filter((item) => item.dataset_id !== id));
    if (dataset?.dataset_id === id) setDataset(null);
  }, [dataset?.dataset_id, setDataset, setDatasets]);

  const value = useMemo(() => ({ dataset, datasets, setDataset, rememberDataset, forgetDataset, eda, setEda, summary, setSummary }),
    [dataset, datasets, setDataset, rememberDataset, forgetDataset, eda, summary]);
  return <DatasetContext.Provider value={value}>{children}</DatasetContext.Provider>;
}

export const useDataset = () => useContext(DatasetContext);
