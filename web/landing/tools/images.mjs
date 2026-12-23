// node shoot.mjs images.mjs   Makes og.png (link preview) from the landing page itself, and touch-icon.png from icon.svg.
export default async ({ page, site }) => {
  const p = await page(1200, 630, { reduced: true, dpr: 1 }); await p.go(); await p.until(`document.querySelector('#land .tap')&&!document.getElementById('open')`);
  await p.js(`document.head.insertAdjacentHTML('beforeend','<style>#land .pill,#land .receipt{display:none!important}.mark{font-size:24px!important}.mark svg{width:32px!important;height:27px!important}#land .words{--f:152px!important}#land .sub{font-size:32px!important;padding-bottom:6px!important}#land .send{font-size:97px!important}#land .foot{padding-bottom:34px!important}</style>')`);
  await p.sleep(300); await p.shot(site + '/og.png');
  const i = await page(180, 180, { dpr: 1, mobile: false }); await i.go('icon.svg'); await i.sleep(300);
  await i.js(`document.documentElement.firstElementChild.setAttribute('rx','0')`); await i.shot(site + '/touch-icon.png');
};
