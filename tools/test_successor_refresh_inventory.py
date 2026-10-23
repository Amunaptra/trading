"""Exact /proc argv parser and signal safety, never signals a real process."""
import signal
import unittest
from unittest.mock import MagicMock,patch
from tools import deploy_successor_quote_shards as m


class RefreshInventoryTests(unittest.TestCase):
    def proc(self,pid,args=None):
        proc=MagicMock();proc.name=str(pid)
        if args is None:args=['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root',str(m.ROOT)]
        proc.__truediv__.return_value.read_bytes.return_value=('\0'.join(args)+'\0').encode()
        return proc

    def test_real_null_separator_and_exact_root_not_partial_match(self):
        with patch.object(m,'Path') as paths:
            paths.return_value.iterdir.return_value=[self.proc(19),self.proc(20,['python3','other']),self.proc(21,['python3','-m','execution_layer_v4.successor_demo_consumer_v2','--root','/other'])]
            self.assertEqual(m.consumer_pids(),[19])

    def test_zero_and_multiple_matches_never_signal_and_report_actual_count(self):
        for rows in ([],[self.proc(19),self.proc(20)]):
            with patch.object(m,'Path') as paths,patch.object(m.os,'kill') as kill:
                paths.return_value.iterdir.return_value=rows
                with self.assertRaisesRegex(ValueError,'exact_single_consumer_required:'+str(len(rows))):m.refresh()
                kill.assert_not_called()

    def test_single_exact_match_signals_only_that_pid_once(self):
        with patch.object(m,'Path') as paths,patch.object(m.os,'kill') as kill:
            paths.return_value.iterdir.return_value=[self.proc(19)]
            self.assertEqual(m.refresh(),[19]);kill.assert_called_once_with(19,signal.SIGTERM)

    def test_unreadable_exited_process_is_not_a_match(self):
        gone=self.proc(19);gone.__truediv__.return_value.read_bytes.side_effect=FileNotFoundError()
        with patch.object(m,'Path') as paths:
            paths.return_value.iterdir.return_value=[gone,self.proc(20)]
            self.assertEqual(m.consumer_pids(),[20])


if __name__=='__main__':unittest.main()
