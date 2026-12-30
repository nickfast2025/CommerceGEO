<?php
declare(strict_types=1);

// Test doubles only for wiring. EC-CUBE computes SKU, visibility, price and stock.
namespace Doctrine\Common\Collections {
    interface Collection {}
    class ArrayCollection extends \ArrayObject implements Collection {}
}
namespace Symfony\Component\Asset {
    class Packages {
        public function getUrl(string $file, string $package): string {
            return "/images/" . $file;
        }
    }
}
namespace Symfony\Component\EventDispatcher {
    interface EventDispatcherInterface {}
    class NoPlugins implements EventDispatcherInterface {
        public function dispatch(object $event, string $name): object {
            return $event;
        }
    }
}
namespace Eccube\Event {
    class EccubeEvents {
        public const FRONT_PRODUCT_DETAIL_JSON_LD = 'test.json_ld';
    }
    class EventArgs {
        public function __construct(private array $args) {}
        public function getArgument(string $key): mixed {return $this->args[$key];}
    }
}
namespace {
    use Eccube\Entity\Product;
    use Eccube\Entity\ProductClass;
    use Eccube\Service\ProductStructuredDataService;
    use Symfony\Component\Asset\Packages;
    use Symfony\Component\EventDispatcher\NoPlugins;

    $dir = $argv[1] ?? __DIR__ . '/sources';
    $files = [];
    $manifest = json_decode(file_get_contents(__DIR__ . '/source.json'), true, 512, JSON_THROW_ON_ERROR);
    foreach ($manifest['sha256'] as $path => $sha) {
        $source = $dir . '/' . $path;
        $files[basename($path, '.php')] = $source;
        if (!is_file($source) || hash_file('sha256', $source) !== $sha) {
            throw new RuntimeException("Missing or different source file: $path");
        }
    }
    foreach (['AbstractEntity', 'ProductStock', 'ProductClass', 'Product',
              'StructuredDataDescriptionTrait', 'ProductStructuredDataService'] as $name) {
        require $files[$name];
    }

    function sample(bool $stockA, bool $stockB, int $priceA = 2200, bool $showB = true): array {
        $product = new Product();
        $product->setName('Rice cooker');
        $rows = [];
        $buyable = [];
        foreach ([['RC-A', $priceA, $stockA, true], ['RC-B', 1100, $stockB, $showB]]
                 as [$code, $price, $stock, $visible]) {
            $variant = new ProductClass();
            $variant->setCode($code)->setVisible($visible)->setStockUnlimited(false)
                ->setStock($stock ? '1' : '0')->setPrice02((string) intdiv($price * 10, 11))
                ->setPrice02IncTax((string) $price);
            $product->addProductClass($variant);
            $rows[] = ['sku' => $code, 'priceJPY' => (int) $variant->getPrice02IncTax(),
                       'stock' => $variant->getStockFind(), 'visible' => $variant->isVisible()];
            if ($variant->isVisible() && $variant->getStockFind()) {
                $buyable[$code] = (int) $variant->getPrice02IncTax();
            }
        }
        $service = new ProductStructuredDataService(new NoPlugins(), new Packages());
        $payload = $service->createProductJsonLd($product, 'https://example.org',
            'https://example.org/products/detail/1', 'JPY');
        return ['variants' => $rows, 'jsonld' => $payload,
                'minimumInStockJPY' => $buyable ? min($buyable) : null];
    }

    $cases = [
        'high_only' => sample(true, false),
        'low_only' => sample(false, true),
        'both' => sample(true, true),
        'neither' => sample(false, false),
        'equal_price' => sample(false, true, 1100),
        'hidden_low' => sample(true, true, 2200, false),
    ];
    if ($cases['high_only']['jsonld'] !== $cases['low_only']['jsonld']
        || $cases['both']['jsonld'] !== $cases['high_only']['jsonld']) {
        throw new RuntimeException('The aggregate changed when stock moved.');
    }
    $expected = [
        'high_only' => ['AggregateOffer', 'InStock', 1100, 2200],
        'low_only' => ['AggregateOffer', 'InStock', 1100, 1100],
        'both' => ['AggregateOffer', 'InStock', 1100, 1100],
        'neither' => ['AggregateOffer', 'OutOfStock', 1100, null],
        'equal_price' => ['Offer', 'InStock', 1100, 1100],
        'hidden_low' => ['Offer', 'InStock', 2200, 2200],
    ];
    foreach ($cases as $name => $case) {
        $offer = $case['jsonld']['offers'];
        $result = [$offer['@type'], $offer['availability'], (int) ($offer['lowPrice'] ?? $offer['price']),
                   $case['minimumInStockJPY']];
        if ($result !== $expected[$name] || $case['jsonld']['sku'] !== 'RC-A'
            || ($offer['@type'] === 'AggregateOffer'
                && ($offer['offerCount'] !== 2 || (int) $offer['highPrice'] !== 2200))) {
            throw new RuntimeException('Unexpected result in ' . $name);
        }
    }
    echo json_encode($cases, JSON_THROW_ON_ERROR | JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES), "\n";
}
