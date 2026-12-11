const assert = require('node:assert/strict');
const { spawn } = require('node:child_process');
const path = require('node:path');
const { after, before, test } = require('node:test');
const { chromium, devices } = require('playwright');
const { expect } = require('playwright/test');

let browser;

before(async () => {
  const options = { headless: true };
  if (process.env.BROWSER_EXECUTABLE) {
    options.executablePath = process.env.BROWSER_EXECUTABLE;
  } else if (process.env.BROWSER_CHANNEL) {
    options.channel = process.env.BROWSER_CHANNEL;
  }
  browser = await chromium.launch(options);
});

after(async () => {
  await browser?.close();
});

async function startApp(t) {
  const args = ['-X', 'utf8', '-B', '-u', '-m', 'anden', '--port', '0'];
  const server = spawn(process.env.PYTHON || 'python', args, {
    cwd: path.resolve(__dirname, '..'),
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true,
  });
  const closed = new Promise(resolve => server.once('close', resolve));
  let output = '';
  server.stderr.setEncoding('utf8').on('data', data => { output += data; });
  t.after(async () => {
    if (server.exitCode === null && server.signalCode === null) server.kill();
    const timeout = setTimeout(() => server.kill('SIGKILL'), 2_000);
    try {
      await closed;
    } finally {
      clearTimeout(timeout);
    }
  });
  const url = await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(new Error(`Tiempo de inicio agotado para Andén. ${output}`)), 30_000);
    server.once('error', err => { clearTimeout(timeout); reject(err); });
    server.once('exit', code => {
      clearTimeout(timeout);
      reject(new Error(`Andén terminó con código ${code}. ${output}`));
    });
    let stdout = '';
    server.stdout.setEncoding('utf8').on('data', data => {
      stdout += data;
      const match = /http:\/\/127\.0\.0\.1:\d+(?=[/\s])/.exec(stdout);
      if (match) {
        clearTimeout(timeout);
        resolve(match[0]);
      }
    });
  });
  const health = await fetch(`${url}/api/health`, { signal: AbortSignal.timeout(5_000) });
  assert.equal(health.status, 200, '/api/health de Andén');
  return url;
}

async function openApp(t, url, mobile = false) {
  const device = mobile ? devices['Pixel 7'] : { viewport: { width: 1366, height: 900 } };
  const page = await browser.newPage({ ...device, locale: 'es-AR' });
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  t.after(async () => {
    await page.context().close();
    assert.deepEqual(errors, [], 'Errores de JavaScript en el navegador');
  });
  const response = await page.goto(url);
  assert.equal(response.status(), 200, 'Página inicial');
  return page;
}

async function expectNoHorizontalOverflow(page) {
  const dimensions = await page.evaluate(() => ({
    page: document.documentElement.scrollWidth,
    viewport: document.documentElement.clientWidth,
  }));
  assert.ok(dimensions.page <= dimensions.viewport + 1, JSON.stringify(dimensions));
}

// La comparación toma los conteos publicados en day.csv para el 3 y el 10 de agosto.
test('Andén · reproducir un corte histórico y evaluar dos capacidades', async t => {
  const page = await openApp(t, await startApp(t));
  const date = page.getByLabel('Datos disponibles hasta');
  const capacity = page.getByLabel('Capacidad planificada');
  await expect(date).toBeEnabled();
  await date.fill('2012-08-09');
  await expect(page.locator('#target-date')).toContainText(/10.+agosto/i);
  const displayedCount = async id => Number((await page.locator(id).innerText()).replace(/\D/g, ''));
  assert.equal(await displayedCount('#baseline'), 7175, 'Viajes de la semana anterior');
  const lower = await displayedCount('#lower');
  const point = await displayedCount('#point');
  const upper = await displayedCount('#upper');
  assert.ok(lower > 0 && lower < point && point < upper, `Intervalo ${lower}–${upper}, estimación ${point}`);
  const calculate = page.getByRole('button', { name: 'Calcular escenario' });
  await capacity.fill('5000');
  await calculate.click();
  await expect(page.locator('#capacity-result')).toContainText('habrían faltado 786 viajes');
  await capacity.fill('8000');
  await calculate.click();
  await expect(page.locator('#capacity-result')).toContainText(/margen para 2[.\s]?214 viajes/);
  assert.equal(await displayedCount('#point'), point, 'La capacidad no altera la demanda pronosticada');
  await page.getByText('Ver datos del gráfico', { exact: true }).click();
  await expect(page.locator('#history-rows tr').last()).toContainText(/pronóstico/i);
  await page.getByText('Comparar resultados por mes', { exact: true }).click();
  await expect(page.locator('#monthly-rows tr')).toHaveCount(9);
});

test('Andén móvil · respetar los límites del histórico y validar la capacidad', async t => {
  const page = await openApp(t, await startApp(t), true);
  const date = page.getByLabel('Datos disponibles hasta');
  const previous = page.getByRole('button', { name: 'Corte anterior' });
  const next = page.getByRole('button', { name: 'Corte siguiente' });
  await expect(date).toBeEnabled();
  await expect(date).toHaveValue('2012-12-31');
  await expect(next).toBeDisabled();
  await expect(page.locator('#capacity-result')).toContainText('fuera del histórico');
  await previous.click();
  await expect(date).toHaveValue('2012-12-30');
  await expect(page.locator('#target-date')).toContainText(/31.+diciembre/i);
  await next.click();
  await expect(page.locator('#target-date')).toContainText(/1.+enero/i);
  await date.fill('2012-03-31');
  await expect(previous).toBeDisabled();
  await expect(page.locator('#target-date')).toContainText(/1.+abril/i);
  const capacity = page.getByLabel('Capacidad planificada');
  await capacity.fill('-1');
  await page.getByRole('button', { name: 'Calcular escenario' }).click();
  assert.equal(await capacity.evaluate(input => input.validity.rangeUnderflow), true);
  await expectNoHorizontalOverflow(page);
});
