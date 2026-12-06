package com.acme.catalog;

import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

/** REST controller exposing the catalog. */
@RestController
@RequestMapping("/api/catalog")
public class CatalogController {
    private final CatalogService service;

    public CatalogController(CatalogService service) {
        this.service = service;
    }

    /** List items of a category. */
    @GetMapping("/items")
    public List<Item> list(@RequestParam(required = false) String category) {
        return service.findAll(category);
    }

    @GetMapping("/items/{id}")
    public ResponseEntity<Item> get(@PathVariable Long id) {
        return service.find(id).map(ResponseEntity::ok).orElse(ResponseEntity.notFound().build());
    }

    @PostMapping("/items")
    @ResponseStatus(HttpStatus.CREATED)
    public Item create(@RequestBody ItemRequest request) {
        return service.create(request);
    }
}
