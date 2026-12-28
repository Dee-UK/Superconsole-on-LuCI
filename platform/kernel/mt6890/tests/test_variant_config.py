from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOL=Path(__file__).resolve().parents[1]/'tools/variant-config.py'
def run(*args):return subprocess.run([sys.executable,'-I',str(TOOL),*map(str,args)],capture_output=True,text=True)

class Variants(unittest.TestCase):
    def test_e5_storage_selection(self):
        r=run('e5-250ma');self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn('# CONFIG_MMC is not set',r.stdout)
        self.assertIn('CONFIG_MTD_UBI=y',r.stdout)
        self.assertIn('CONFIG_MTD_NANDX_V2=y',r.stdout)
        self.assertNotIn('CONFIG_MMC_MTK=y',r.stdout)
    def test_y5_independent_storage_selection(self):
        r=run('y5-210mu');self.assertEqual(r.returncode,0,r.stderr)
        self.assertIn('CONFIG_MMC_MTK=y',r.stdout)
        self.assertIn('CONFIG_EXT4_FS=y',r.stdout)
        with tempfile.TemporaryDirectory() as t:
            config=Path(t)/'config';config.write_text(r.stdout.replace('CONFIG_EXT4_FS=y','CONFIG_EXT4_FS=m'))
            self.assertNotEqual(run('y5-210mu','--check',config).returncode,0)
        self.assertIn('# CONFIG_MTD_UBI is not set',r.stdout)
        self.assertIn('# CONFIG_MTD_NANDX_V2 is not set',r.stdout)
    def test_switch_implementation_is_variant_scoped(self):
        e5=run('e5-250ma').stdout;y5=run('y5-210mu').stdout
        self.assertIn('CONFIG_SWCONFIG=y',e5)
        self.assertIn('CONFIG_MT753X_GSW=y',e5)
        self.assertIn('# CONFIG_NET_DSA is not set',e5)
        for symbol in ('CONFIG_SWCONFIG','CONFIG_MT753X_GSW','CONFIG_NET_DSA'):
            disabled='# '+symbol+' is not set'
            self.assertIn(disabled,y5)
            for value in ('y','m'):
                with tempfile.TemporaryDirectory() as t:
                    config=Path(t)/'config';config.write_text(y5.replace(disabled,symbol+'='+value))
                    self.assertNotEqual(run('y5-210mu','--check',config).returncode,0)
    def test_dsa_candidate_retains_default_reference(self):
        dsa=run('e5-250ma','--switching','dsa-mt7530')
        self.assertEqual(dsa.returncode,0,dsa.stderr)
        self.assertIn('CONFIG_NET_DSA_MT7530_MDIO=m',dsa.stdout)
        self.assertIn('# CONFIG_MT753X_GSW is not set',dsa.stdout)
        self.assertIn('# CONFIG_HW_NAT is not set',dsa.stdout)
        self.assertIn('CONFIG_MT753X_GSW=y',run('e5-250ma').stdout)
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'config';p.write_text(dsa.stdout)
            self.assertEqual(run('e5-250ma','--switching','dsa-mt7530','--check',p).returncode,0)
            self.assertNotEqual(run('e5-250ma','--check',p).returncode,0)
    def test_medmcu_features_are_explicit_and_y5_software_forwarding(self):
        e5=run('e5-250ma').stdout;y5=run('y5-210mu').stdout
        for feature in ('MTK_MEDMCU_LK_RESERVED','MTK_MEDMCU_V1_SHORT_RESOURCES'):
            if feature=='MTK_MEDMCU_LK_RESERVED': self.assertIn('# CONFIG_'+feature+' is not set',e5)
            else: self.assertIn('CONFIG_'+feature+'=y',e5)
            self.assertIn('CONFIG_'+feature+'=y',y5)
        for feature in ('HW_NAT','EDMA_RX'):
            self.assertIn('# CONFIG_'+feature+' is not set',y5)
            self.assertNotIn('# CONFIG_'+feature+' is not set',e5)
    def test_effective_config_omits_disabled_children(self):
        text=run('e5-250ma').stdout
        # Real olddefconfig can omit invisible MMC descendants; parent is n.
        text='\n'.join(l for l in text.splitlines() if not l.startswith('# CONFIG_MMC_'))+'\n'
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'config';p.write_text(text)
            r=run('e5-250ma','--check',p);self.assertEqual(r.returncode,0,r.stderr)
            p.write_text(text.replace('# CONFIG_MMC is not set','CONFIG_MMC=y'))
            self.assertNotEqual(run('e5-250ma','--check',p).returncode,0)
            p.write_text(text.replace('CONFIG_MTD_UBI=y',''))
            self.assertNotEqual(run('e5-250ma','--check',p).returncode,0)

    def test_med_firmware_buffer_capacity_is_variant_scoped(self):
        symbol='CONFIG_MTK_ECCCI_DPMAIF_SHRINK_MEM_FEATURE'
        disabled='# '+symbol+' is not set'
        for args, selected, wrong in (
                (['y5-210mu'], disabled, symbol+'=y'),
                (['e5-250ma'], symbol+'=y', disabled),
                (['e5-250ma','--switching','dsa-mt7530'], symbol+'=y', disabled)):
            with self.subTest(args=args), tempfile.TemporaryDirectory() as t:
                text=run(*args).stdout
                self.assertIn(selected,text)
                config=Path(t)/'config'
                for replacement in (selected,wrong,symbol+'=m',''):
                    config.write_text(text.replace(selected,replacement))
                    result=run(*args,'--check',config)
                    self.assertEqual(result.returncode==0,replacement==selected,result.stderr)
                    if replacement!=selected:
                        self.assertIn('BAT/FBAT',result.stderr)

if __name__=='__main__':unittest.main()
