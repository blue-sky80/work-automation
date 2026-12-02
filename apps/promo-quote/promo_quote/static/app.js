(function () {
  "use strict";

  function readJSON(id, fallback) {
    var node = document.getElementById(id);
    if (!node) return fallback;
    try {
      return JSON.parse(node.textContent || "null") || fallback;
    } catch (err) {
      return fallback;
    }
  }

  function esc(value) {
    return String(value === null || value === undefined ? "" : value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function num(value) {
    var n = parseFloat(String(value === null || value === undefined ? "" : value).replace(/,/g, ""));
    return isNaN(n) ? 0 : n;
  }

  function won(value) {
    return num(value).toLocaleString("ko-KR") + "원";
  }

  function setText(id, text) {
    var node = document.getElementById(id);
    if (node) node.textContent = text;
  }

  /* ---------------- 확인 대화상자 ---------------- */
  function initConfirm() {
    document.querySelectorAll("[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        if (!window.confirm(form.getAttribute("data-confirm"))) {
          event.preventDefault();
        }
      });
    });
  }

  /* ---------------- 자동 제출 ---------------- */
  function initAutoSubmit() {
    document.querySelectorAll("[data-autosubmit]").forEach(function (field) {
      field.addEventListener("change", function () {
        var form = field.closest("form");
        if (form) form.submit();
      });
    });
  }

  /* ---------------- 제안서: 제품 검색 필터 ---------------- */
  function initProposalSearch() {
    var input = document.getElementById("proposal-product-search");
    if (!input) return;
    var options = Array.prototype.slice.call(document.querySelectorAll(".product-option"));
    input.addEventListener("input", function () {
      var q = input.value.trim().toLowerCase();
      options.forEach(function (option) {
        var haystack = (option.getAttribute("data-name") || "").toLowerCase();
        option.style.display = !q || haystack.indexOf(q) !== -1 ? "" : "none";
      });
    });
  }

  /* ---------------- 견적서 작성 폼 ---------------- */
  function initQuoteForm() {
    var form = document.getElementById("quote-form");
    if (!form) return;

    var clients = readJSON("clients-data", []);
    var products = readJSON("products-data", []);
    var contacts = readJSON("contacts-data", []);
    var itemsBody = document.getElementById("item-rows");
    var extrasBody = document.getElementById("extra-rows");
    var clientSelect = document.getElementById("client_id");
    var contactSelect = document.getElementById("contact_id");
    var preview = document.getElementById("client-preview");

    function itemRowHtml(item) {
      item = item || {};
      return (
        '<tr class="item-row">' +
        '<td class="col-no"></td>' +
        '<td><input type="text" name="item_name" value="' + esc(item.name || "") + '" placeholder="예: 스테인리스 텀블러" autocomplete="off"></td>' +
        '<td><input type="text" name="item_spec" value="' + esc(item.spec || "") + '" placeholder="규격 / 색상" autocomplete="off"></td>' +
        '<td><input type="text" name="item_print_method" value="' + esc(item.print_method || "") + '" list="print-methods" placeholder="인쇄방식" autocomplete="off"></td>' +
        '<td><input type="number" name="item_quantity" min="1" step="1" value="' + esc(item.quantity === 0 ? "" : item.quantity || 1) + '"></td>' +
        '<td><input type="number" name="item_unit_price" min="0" step="1" value="' + esc(item.unit_price === 0 ? "0" : item.unit_price || "") + '" placeholder="0"></td>' +
        '<td class="col-amount">0원</td>' +
        '<td><input type="text" name="item_note" value="' + esc(item.note || "") + '" placeholder="비고" autocomplete="off"></td>' +
        '<td class="col-actions"><button type="button" class="row-actions" data-remove-row title="행 삭제" aria-label="행 삭제">&times;</button></td>' +
        "</tr>"
      );
    }

    function extraRowHtml(extra) {
      extra = extra || {};
      return (
        '<tr class="extra-row">' +
        '<td class="col-no"></td>' +
        '<td><input type="text" name="extra_label" value="' + esc(extra.label || "") + '" list="extra-labels" placeholder="예: 인쇄판비, 배송비" autocomplete="off"></td>' +
        '<td class="col-amount">0원</td>' +
        '<td><input type="text" name="extra_amount" inputmode="numeric" value="' + esc(extra.amount === 0 ? "0" : extra.amount || "") + '" placeholder="0"></td>' +
        '<td><input type="text" name="extra_note" value="' + esc(extra.note || "") + '" placeholder="비고" autocomplete="off"></td>' +
        '<td class="col-actions"><button type="button" class="row-actions" data-remove-row title="행 삭제" aria-label="행 삭제">&times;</button></td>' +
        "</tr>"
      );
    }

    function isRowBlank(row) {
      var fields = ["item_name", "item_spec", "item_unit_price", "item_note"];
      for (var i = 0; i < fields.length; i += 1) {
        var input = row.querySelector('[name="' + fields[i] + '"]');
        if (input && input.value.trim() !== "") return false;
      }
      return true;
    }

    function addItemRow(item) {
      var rows = itemsBody.querySelectorAll("tr");
      if (rows.length === 1 && isRowBlank(rows[0])) {
        itemsBody.innerHTML = itemRowHtml(item);
      } else {
        itemsBody.insertAdjacentHTML("beforeend", itemRowHtml(item));
      }
      recalc();
    }

    function addExtraRow(extra) {
      extrasBody.insertAdjacentHTML("beforeend", extraRowHtml(extra));
      recalc();
    }

    function recalc() {
      var itemTotal = 0;
      itemsBody.querySelectorAll("tr").forEach(function (row, index) {
        var no = row.querySelector(".col-no");
        if (no) no.textContent = String(index + 1);
        var qtyInput = row.querySelector('[name="item_quantity"]');
        var priceInput = row.querySelector('[name="item_unit_price"]');
        var amount = num(qtyInput && qtyInput.value) * num(priceInput && priceInput.value);
        itemTotal += amount;
        var cell = row.querySelector(".col-amount");
        if (cell) cell.textContent = won(amount);
      });

      var extraTotal = 0;
      extrasBody.querySelectorAll("tr").forEach(function (row, index) {
        var no = row.querySelector(".col-no");
        if (no) no.textContent = String(index + 1);
        var amount = num((row.querySelector('[name="extra_amount"]') || {}).value);
        extraTotal += amount;
        var cell = row.querySelector(".col-amount");
        if (cell) cell.textContent = won(amount);
      });

      var supply = itemTotal + extraTotal;
      var vat = Math.round(supply / 10);
      setText("total-item", won(itemTotal));
      setText("total-extra", won(extraTotal));
      setText("total-supply", won(supply));
      setText("total-vat", won(vat));
      setText("total-grand", won(supply + vat));
    }

    function filterContacts() {
      if (!contactSelect) return;
      var clientId = clientSelect.value;
      var firstMatch = null;
      Array.prototype.forEach.call(contactSelect.options, function (option) {
        if (!option.dataset.client) return;
        var match = !clientId || option.dataset.client === clientId;
        option.hidden = !match;
        option.disabled = !match;
        if (match && !firstMatch) firstMatch = option;
      });
      var selected = contactSelect.options[contactSelect.selectedIndex];
      if (!selected || selected.disabled) {
        var primary = Array.prototype.filter.call(contactSelect.options, function (option) {
          return option.dataset.client === clientId && option.dataset.primary === "1";
        })[0];
        contactSelect.value = firstMatch ? (primary || firstMatch).value : "";
      }
      renderClientPreview();
    }

    function renderClientPreview() {
      if (!preview) return;
      var selected = clients.filter(function (client) {
        return String(client.id) === String(clientSelect.value);
      })[0];
      if (!selected) {
        preview.hidden = true;
        preview.innerHTML = "";
        return;
      }
      var contact = contacts.filter(function (row) {
        return String(row.id) === String(contactSelect ? contactSelect.value : "");
      })[0];
      preview.hidden = false;
      preview.innerHTML = [
        ["수신 담당자", contact ? contact.name + (contact.role ? " · " + contact.role : "") : "대표 담당자"],
        ["담당자 연락처", contact ? contact.phone || "-" : selected.phone || "-"],
        ["담당자 이메일", contact ? contact.email || "-" : selected.email || "-"],
        ["사업자번호", selected.business_no || "-"],
        ["주소", selected.address || "-"],
        ["대표자", selected.ceo_name || "-"],
      ]
        .map(function (pair) {
          return '<div><span class="label">' + pair[0] + "</span><strong>" + esc(pair[1]) + "</strong></div>";
        })
        .join("");
    }

    function renderProductResults() {
      var search = document.getElementById("product-search");
      var results = document.getElementById("product-results");
      if (!search || !results) return;
      var q = search.value.trim().toLowerCase();
      var found = products
        .filter(function (product) {
          var haystack = [product.name, product.category, product.spec, product.colors].join(" ").toLowerCase();
          return !q || haystack.indexOf(q) !== -1;
        })
        .slice(0, 12);
      if (!found.length) {
        results.innerHTML = '<div class="picker-empty">검색 결과가 없습니다. 제품관리에서 먼저 등록해 보세요.</div>';
        return;
      }
      results.innerHTML = found
        .map(function (product) {
          var meta = [product.category, product.spec].filter(Boolean).join(" · ");
          var price = num(product.base_price).toLocaleString("ko-KR") + "원";
          return (
            '<button type="button" class="picker-item" data-product-id="' + product.id + '">' +
            '<span class="pi-name"><span>' + esc(product.name) + "</span><span>" + price + "</span></span>" +
            '<span class="pi-meta">' + esc(meta) + " · MOQ " + num(product.moq).toLocaleString("ko-KR") + "개</span>" +
            "</button>"
          );
        })
        .join("");
    }

    itemsBody.addEventListener("click", function (event) {
      var button = event.target.closest("[data-remove-row]");
      if (!button) return;
      var row = button.closest("tr");
      if (itemsBody.querySelectorAll("tr").length <= 1) {
        row.querySelectorAll("input").forEach(function (input) {
          input.value = input.name === "item_quantity" ? "1" : "";
        });
      } else {
        row.remove();
      }
      recalc();
    });

    extrasBody.addEventListener("click", function (event) {
      var button = event.target.closest("[data-remove-row]");
      if (!button) return;
      button.closest("tr").remove();
      recalc();
    });

    form.addEventListener("input", recalc);

    document.getElementById("add-item").addEventListener("click", function () {
      addItemRow({ quantity: 1 });
      recalc();
    });
    document.getElementById("add-extra").addEventListener("click", function () {
      addExtraRow({});
    });

    clientSelect.addEventListener("change", filterContacts);
    if (contactSelect) contactSelect.addEventListener("change", renderClientPreview);
    filterContacts();

    var productSearch = document.getElementById("product-search");
    var productResults = document.getElementById("product-results");
    if (productSearch) {
      productSearch.addEventListener("input", renderProductResults);
      renderProductResults();
    }
    if (productResults) {
      productResults.addEventListener("click", function (event) {
        var button = event.target.closest("[data-product-id]");
        if (!button) return;
        var id = button.getAttribute("data-product-id");
        var product = products.filter(function (item) {
          return String(item.id) === String(id);
        })[0];
        if (!product) return;
        addItemRow({
          name: product.name,
          spec: [product.spec, (product.colors || "").split(",")[0]].filter(Boolean).join(" / "),
          print_method: (product.print_methods || [])[0] || "",
          quantity: product.moq || 1,
          unit_price: product.base_price || 0,
          note: "",
        });
        if (num(product.plate_cost) > 0) {
          addExtraRow({ label: product.name + " 인쇄판비", amount: product.plate_cost });
        }
      });
    }

    renderClientPreview();
    recalc();
  }

  document.addEventListener("DOMContentLoaded", function () {
    initConfirm();
    initAutoSubmit();
    initProposalSearch();
    initQuoteForm();
  });
})();
